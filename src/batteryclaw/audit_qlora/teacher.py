from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from jsonschema import ValidationError

from .canonical import canonical_bytes, sha256_bytes, write_json_atomic
from .contracts import locked_diff, schema_hashes, validate_contract


TEACHER_LANGUAGE_VERSION = "teacher-language/v1"
PROMPT_VERSIONS = ("writer-v1", "json-repair-v1", "locked-repair-v1")


class TeacherValidationError(ValueError):
    def __init__(
        self,
        message: str,
        *,
        kind: str = "content",
        diffs: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.diffs = diffs or []


class TeacherGenerationError(RuntimeError):
    pass


@dataclass(frozen=True)
class TeacherGenerationResult:
    target_key: str
    request: dict[str, Any]
    completion: dict[str, Any]
    status: dict[str, Any]


class TeacherStatusStore:
    def __init__(self, root: Path | str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def path_for(self, target_key: str) -> Path:
        return self.root / f"{sha256_bytes(target_key.encode('utf-8'))}.json"

    def load(self, target_key: str) -> dict[str, Any] | None:
        path = self.path_for(target_key)
        if not path.exists():
            return None
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise TeacherGenerationError(f"invalid status record for {target_key}")
        return loaded

    def load_valid(
        self,
        target_key: str,
        *,
        request_hash: str,
        model: str,
        schemas: dict[str, str],
    ) -> dict[str, Any] | None:
        status = self.load(target_key)
        if not status or not status.get("valid"):
            return None
        if status.get("request_hash") != request_hash:
            return None
        if status.get("model") != model:
            return None
        if status.get("schema_hashes") != schemas:
            return None
        return dict(status)

    def write(self, status: dict[str, Any]) -> None:
        target_key = str(status["target_key"])
        write_json_atomic(self.path_for(target_key), status)


def build_teacher_request(
    student_input: dict[str, Any],
    locked_oracle: dict[str, Any],
    *,
    repair_state: dict[str, Any] | None = None,
    teacher_prompt_version: str | None = None,
) -> dict[str, Any]:
    validate_contract("student_input", student_input)
    validate_contract("completion", locked_oracle)
    repair_state = repair_state or {
        "mode": "initial",
        "attempt": 0,
        "parser_error": None,
        "invalid_candidate": None,
        "locked_field_diffs": [],
    }
    teacher_prompt_version = teacher_prompt_version or _prompt_version_for(repair_state)

    request = {
        "schema_version": "teacher-request/v1",
        "student_input": deepcopy(student_input),
        "locked_oracle": deepcopy(locked_oracle),
        "writable_json_pointers": _writable_json_pointers(locked_oracle),
        "teacher_prompt_version": teacher_prompt_version,
        "teacher_language_version": TEACHER_LANGUAGE_VERSION,
        "allowed_rationales": _allowed_rationales(student_input, locked_oracle),
        "allowed_summaries": [_allowed_summary(locked_oracle)],
        "repair_state": deepcopy(repair_state),
    }
    validate_contract("teacher_request", request)
    return request


def validate_teacher_completion(
    request: dict[str, Any],
    completion: dict[str, Any],
) -> dict[str, Any]:
    try:
        validate_contract("completion", completion)
    except (ValidationError, ValueError) as exc:
        raise TeacherValidationError(
            f"candidate violates completion contract: {exc}",
            kind="locked_fields",
            diffs=[{"error": str(exc)}],
        ) from exc

    diffs = locked_diff(request, completion)
    if diffs:
        raise TeacherValidationError(
            "candidate changed locked oracle fields",
            kind="locked_fields",
            diffs=diffs,
        )

    visible_refs = {
        item["evidence_id"]
        for item in request["student_input"]["visible_evidence"]
        if isinstance(item, dict) and "evidence_id" in item
    }
    allowed_rationales = request["allowed_rationales"]
    for claim in completion["claims"]:
        claim_id = claim["claim_id"]
        for ref in claim["evidence_refs"]:
            if ref not in visible_refs:
                raise TeacherValidationError(
                    f"unresolved evidence reference {ref!r} in claim {claim_id}",
                    kind="locked_fields",
                    diffs=[{"claim_id": claim_id, "reference_id": ref}],
                )
        for assertion in claim.get("numeric_assertions", []):
            reference_id = assertion["reference_id"]
            if reference_id not in claim["evidence_refs"]:
                raise TeacherValidationError(
                    f"numeric assertion reference {reference_id!r} is not claimed",
                    kind="locked_fields",
                    diffs=[{"claim_id": claim_id, "reference_id": reference_id}],
                )
        if claim["rationale"] not in allowed_rationales.get(claim_id, []):
            raise TeacherValidationError(
                f"claim {claim_id} rationale is outside closed teacher language",
                kind="content",
                diffs=[{"claim_id": claim_id, "rationale": claim["rationale"]}],
            )

    if completion["audit_summary"] not in request["allowed_summaries"]:
        raise TeacherValidationError(
            "audit summary is outside closed teacher language",
            kind="content",
            diffs=[{"audit_summary": completion["audit_summary"]}],
        )
    return completion


def generate_teacher_target(
    *,
    target_key: str,
    student_input: dict[str, Any],
    locked_oracle: dict[str, Any],
    client: Any,
    model: str,
    request_model: str | None = None,
    status_dir: Path | str | None = None,
    status_store: TeacherStatusStore | None = None,
    max_attempts: int = 3,
) -> TeacherGenerationResult:
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least one")
    if status_dir is not None and status_store is not None:
        raise ValueError("pass either status_dir or status_store, not both")
    store = status_store or (TeacherStatusStore(status_dir) if status_dir else None)

    base_request = build_teacher_request(student_input, locked_oracle)
    request_hash = sha256_bytes(canonical_bytes(base_request))
    schemas = schema_hashes()
    if store:
        resumed = store.load_valid(
            target_key,
            request_hash=request_hash,
            model=model,
            schemas=schemas,
        )
        if resumed:
            resumed["resume_status"] = "resumed"
            return TeacherGenerationResult(
                target_key=target_key,
                request=base_request,
                completion=resumed["completion"],
                status=resumed,
            )

    repair_state = base_request["repair_state"]
    responses: list[dict[str, Any]] = []
    last_error = "no attempts made"
    request = base_request
    for attempt in range(max_attempts):
        request = build_teacher_request(
            student_input,
            locked_oracle,
            repair_state=repair_state,
            teacher_prompt_version=_prompt_version_for(repair_state),
        )
        content = _call_teacher(
            client,
            model=request_model or model,
            request=request,
        )
        responses.append(
            {
                "attempt": attempt,
                "teacher_prompt_version": request["teacher_prompt_version"],
                "raw_response": content,
            }
        )
        try:
            candidate = json.loads(content)
            if not isinstance(candidate, dict):
                raise TypeError("teacher response must be a JSON object")
        except Exception as exc:  # noqa: BLE001 - persisted for deterministic repair.
            last_error = str(exc)
            repair_state = {
                "mode": "json_syntax",
                "attempt": attempt + 1,
                "parser_error": str(exc),
                "invalid_candidate": content,
                "locked_field_diffs": [],
            }
            continue

        try:
            completion = validate_teacher_completion(request, candidate)
        except TeacherValidationError as exc:
            last_error = str(exc)
            repair_state = {
                "mode": "locked_fields",
                "attempt": attempt + 1,
                "parser_error": None,
                "invalid_candidate": candidate,
                "locked_field_diffs": exc.diffs or [{"error": str(exc)}],
            }
            continue

        status = {
            "schema_version": "teacher-status/v1",
            "target_key": target_key,
            "valid": True,
            "request_hash": request_hash,
            "model": model,
            "model_identity_hash": sha256_bytes(model.encode("utf-8")),
            "schema_hashes": schemas,
            "attempts": attempt + 1,
            "completion": completion,
            "responses": responses,
            "resume_status": "generated",
        }
        if store:
            store.write(status)
        return TeacherGenerationResult(
            target_key=target_key,
            request=request,
            completion=completion,
            status=status,
        )

    failure_status = {
        "schema_version": "teacher-status/v1",
        "target_key": target_key,
        "valid": False,
        "request_hash": request_hash,
        "model": model,
        "model_identity_hash": sha256_bytes(model.encode("utf-8")),
        "schema_hashes": schemas,
        "attempts": max_attempts,
        "completion": None,
        "responses": responses,
        "last_error": last_error,
    }
    if store:
        store.write(failure_status)
    raise TeacherGenerationError(
        f"teacher generation exhausted {max_attempts} attempts for {target_key}: {last_error}"
    )


def write_teacher_targets_jsonl(
    store: TeacherStatusStore,
    target_keys: list[str],
    output_path: Path | str,
) -> Path:
    rows: list[dict[str, Any]] = []
    for target_key in target_keys:
        status = store.load(target_key)
        if not status or not status.get("valid"):
            raise TeacherGenerationError(f"missing target {target_key}")
        rows.append(
            {
                "schema_version": "teacher-target/v1",
                "target_key": target_key,
                "request_hash": status["request_hash"],
                "model": status["model"],
                "schema_hashes": status["schema_hashes"],
                "completion": status["completion"],
            }
        )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_name(f".{output_path.name}.tmp")
    tmp_path.write_bytes(b"".join(canonical_bytes(row) + b"\n" for row in rows))
    tmp_path.replace(output_path)
    return output_path


def _call_teacher(client: Any, *, model: str, request: dict[str, Any]) -> str:
    messages = _messages_for_request(request)
    if hasattr(client, "chat") and hasattr(client.chat, "completions"):
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0,
            stream=False,
        )
    elif callable(client):
        response = client(model=model, messages=messages, temperature=0, stream=False)
    else:
        raise TypeError("client must be OpenAI-compatible or callable")
    return _response_content(response)


def _messages_for_request(request: dict[str, Any]) -> list[dict[str, str]]:
    prompt_version = request["teacher_prompt_version"]
    prompt = _load_prompt(prompt_version)
    repair_state = request["repair_state"]
    prompt = prompt.format(
        parser_error=repair_state.get("parser_error"),
        invalid_candidate=_canonical_text(repair_state.get("invalid_candidate")),
        locked_field_diffs=_canonical_text(repair_state.get("locked_field_diffs")),
    )
    return [
        {
            "role": "system",
            "content": prompt,
        },
        {
            "role": "user",
            "content": (
                "Teacher request:\n"
                + canonical_bytes(request).decode("utf-8")
            ),
        },
    ]


def _response_content(response: Any) -> str:
    if isinstance(response, str):
        return response
    if isinstance(response, dict):
        choices = response["choices"]
        message = choices[0]["message"]
        return str(message["content"])
    choices = getattr(response, "choices")
    message = getattr(choices[0], "message")
    return str(getattr(message, "content"))


def _writable_json_pointers(locked_oracle: dict[str, Any]) -> list[str]:
    pointers = [
        f"/claims/{index}/rationale" for index, _claim in enumerate(locked_oracle["claims"])
    ]
    pointers.append("/audit_summary")
    return pointers


def _allowed_rationales(
    student_input: dict[str, Any],
    locked_oracle: dict[str, Any],
) -> dict[str, list[str]]:
    reference_paths = {
        item["evidence_id"]: item["field_path"]
        for item in student_input["visible_evidence"]
        if isinstance(item, dict)
    }
    allowed: dict[str, list[str]] = {}
    for claim in locked_oracle["claims"]:
        claim_id = claim["claim_id"]
        refs = _ids_or_none(list(claim["evidence_refs"]))
        status = claim["support_status"]
        if status == "supported":
            strings = [f"Evidence {refs} supports claim {claim_id}."]
        elif status == "unsupported":
            strings = [f"Evidence {refs} does not support claim {claim_id}."]
        elif status == "conflict":
            strings = [f"Evidence {refs} conflicts with claim {claim_id}."]
        else:
            strings = [f"Available evidence {refs} does not resolve claim {claim_id}."]

        for assertion in claim.get("numeric_assertions", []):
            reference_id = assertion["reference_id"]
            field_path = reference_paths.get(reference_id)
            if field_path:
                strings.append(
                    "Recorded "
                    f"{field_path} is {_canonical_scalar(assertion['value'])} "
                    f"{assertion['unit']}."
                )
        allowed[claim_id] = _unique(strings)
    return allowed


def _allowed_summary(locked_oracle: dict[str, Any]) -> str:
    supported = sorted(
        claim["claim_id"]
        for claim in locked_oracle["claims"]
        if claim["support_status"] == "supported"
    )
    other = sorted(
        claim["claim_id"]
        for claim in locked_oracle["claims"]
        if claim["support_status"] != "supported"
    )
    missing = sorted(item["missing_id"] for item in locked_oracle["missing_evidence"])
    return (
        f"Audit risk: {locked_oracle['audit_risk_level']}. "
        f"Supported: {_ids_or_none(supported)}. "
        f"Other findings: {_ids_or_none(other)}. "
        f"Missing evidence: {_ids_or_none(missing)}."
    )


def _prompt_version_for(repair_state: dict[str, Any]) -> str:
    mode = repair_state.get("mode")
    if mode == "initial":
        return "writer-v1"
    if mode == "json_syntax":
        return "json-repair-v1"
    if mode == "locked_fields":
        return "locked-repair-v1"
    raise ValueError(f"unknown teacher repair mode: {mode}")


def _load_prompt(version: str) -> str:
    if version not in PROMPT_VERSIONS:
        raise ValueError(f"unknown teacher prompt version: {version}")
    return (
        resources.files(__package__)
        .joinpath("prompts")
        .joinpath(f"{version}.txt")
        .read_text(encoding="utf-8")
    )


def _ids_or_none(ids: list[str]) -> str:
    return ",".join(sorted(ids)) if ids else "none"


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    unique_values: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        unique_values.append(value)
    return unique_values


def _canonical_scalar(value: Any) -> str:
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )


def _canonical_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    return canonical_bytes(value).decode("utf-8")
