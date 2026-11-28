"""Missing data recovery: deterministic (median) and LLM-based imputation."""
from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.request
import warnings
from typing import List, Dict, Any, Optional

import numpy as np


# ---------------------------------------------------------------------------
# 1. Deterministic imputation (for raw numeric feature matrices)
# ---------------------------------------------------------------------------

def deterministic_impute(
    X: np.ndarray,
    method: str = "median",
    reference_stats: Optional[np.ndarray] = None,
) -> tuple[np.ndarray, List[Dict[str, Any]]]:
    """Fill NaN entries with column statistics from a reference (training) set.

    Parameters
    ----------
    X              : array with NaN entries
    method         : "median" or "mean"
    reference_stats: per-column fill values (shape (n_features,)).
                     If *None*, statistics are computed from *X* itself.

    Returns
    -------
    X_filled : np.ndarray  – no NaN remaining
    tracking : list[dict]  – one entry per imputed cell
    """
    X_out = X.copy().astype(np.float64)
    n_samples, n_features = X_out.shape

    if reference_stats is not None:
        fill_values = reference_stats
    else:
        if method == "median":
            fill_values = np.nanmedian(X_out, axis=0)
        else:
            fill_values = np.nanmean(X_out, axis=0)

    tracking: List[Dict[str, Any]] = []
    nan_mask = np.isnan(X_out)

    for c in range(n_features):
        col_nans = np.where(nan_mask[:, c])[0]
        fv = float(fill_values[c]) if np.isfinite(fill_values[c]) else 0.0
        for r in col_nans:
            X_out[r, c] = fv
            tracking.append({
                "row": int(r),
                "col": int(c),
                "field_name": f"feature_{c}",
                "imputed_value": round(fv, 6),
                "confidence": 0.8,
                "source": f"deterministic_{method}",
            })

    return X_out, tracking


# ---------------------------------------------------------------------------
# 2. LLM-based imputation for *numeric features* (Scenario D)
# ---------------------------------------------------------------------------

def llm_impute_features(
    X_missing: np.ndarray,
    missing_mask: np.ndarray,
    feature_names: List[str],
    X_train_stats: Dict[str, Any],
    model: str = "phi4-mini",
    request_timeout_s: float = 60.0,
) -> tuple[np.ndarray, List[Dict[str, Any]]]:
    """Use an LLM to recover missing **numeric feature** values.

    Only operates on columns listed in ``FEATURE_CLASSES["llm_eligible_numeric"]``
    from :mod:`batteryclaw.robustness`.  For each masked cell on an eligible
    column the LLM is prompted to estimate the value from the remaining
    (already deterministic-imputed) features in the same row.

    Parameters
    ----------
    X_missing      : feature matrix (NaN cells should already be deterministic-
                     imputed so the LLM prompt has context; we **overwrite** the
                     llm-eligible cells that were originally masked).
    missing_mask   : boolean array, shape == X_missing.shape.  True = originally
                     masked cell.
    feature_names  : column names corresponding to X_missing columns.
    X_train_stats  : dict with keys ``mean``, ``std``, ``min``, ``max`` — each a
                     dict mapping feature_name -> float (from training set).
    model          : LLM model name (overridden by env var).

    Returns
    -------
    X_recovered : np.ndarray   – copy with LLM-recovered values written back
    tracking    : list[dict]   – per-cell recovery log
    """
    from batteryclaw.robustness import FEATURE_CLASSES

    llm_eligible = set(FEATURE_CLASSES["llm_eligible_numeric"])
    eligible_col_idx = [i for i, fn in enumerate(feature_names) if fn in llm_eligible]

    X_out = X_missing.copy()
    tracking: List[Dict[str, Any]] = []

    if not eligible_col_idx:
        return X_out, tracking

    # Group missing eligible cells by row so one LLM request can recover all
    # row-local engineered features at once. This preserves the Scenario D
    # behavior while reducing the request count from "per cell" to "per row".
    row_to_missing_cols: Dict[int, List[int]] = {}
    for c in eligible_col_idx:
        rows_masked = np.where(missing_mask[:, c])[0]
        for r in rows_masked:
            row_to_missing_cols.setdefault(int(r), []).append(int(c))

    if not row_to_missing_cols:
        return X_out, tracking

    # LLM client setup
    backend = os.environ.get("BATTERYCLAW_LLM_BACKEND", "openai")
    llm_model = os.environ.get("BATTERYCLAW_LLM_IMPUTE_MODEL", model)
    base_url = os.environ.get("OPENAI_BASE_URL", "http://localhost:11434/v1")
    api_key = os.environ.get("OPENAI_API_KEY", "ollama")

    timeout_s = float(os.environ.get("BATTERYCLAW_LLM_TIMEOUT_S", request_timeout_s))
    batch_size = int(os.environ.get("BATTERYCLAW_LLM_IMPUTE_BATCH_SIZE", "4"))

    import re as _re

    def request_chat_completion(prompt_text: str) -> str | None:
        url = base_url.rstrip("/") + "/chat/completions"
        payload = {
            "model": llm_model,
            "messages": [
                {"role": "system", "content": "Return only minified JSON. No prose."},
                {"role": "user", "content": prompt_text},
            ],
            "temperature": 0,
            "max_tokens": 64,
        }
        try:
            resp = subprocess.run(
                [
                    "curl",
                    "--silent",
                    "--show-error",
                    "--max-time",
                    str(int(timeout_s)),
                    "-X",
                    "POST",
                    url,
                    "-H",
                    "Content-Type: application/json",
                    "-H",
                    f"Authorization: Bearer {api_key}",
                    "-d",
                    json.dumps(payload),
                ],
                capture_output=True,
                text=True,
                check=True,
                timeout=timeout_s + 5,
            )
            resp_payload = json.loads(resp.stdout)
            return resp_payload["choices"][0]["message"]["content"].strip()
        except Exception:
            return None

    row_ids = sorted(row_to_missing_cols)
    for start in range(0, len(row_ids), batch_size):
        batch_rows = row_ids[start:start + batch_size]
        bounds_by_row: Dict[int, Dict[str, tuple[float, float, float]]] = {}
        prompt_rows = []

        for r in batch_rows:
            missing_cols = sorted(row_to_missing_cols[r])
            missing_fields = [feature_names[c] for c in missing_cols]

            known_values = {}
            for j, fname in enumerate(feature_names):
                if j not in missing_cols:
                    if len(known_values) < 10:
                        known_values[fname] = round(float(X_out[r, j]), 4)

            prompt_rows.append(json.dumps({
                f"row_{r}": {
                    "known": known_values,
                    "missing": missing_fields,
                }
            }, separators=(",", ":")))

            bounds_by_row[r] = {}
            for fn in missing_fields:
                t_mean = X_train_stats.get("mean", {}).get(fn, 0.0)
                t_std = X_train_stats.get("std", {}).get(fn, 1.0)
                t_min = X_train_stats.get("min", {}).get(fn, t_mean - 3 * t_std)
                t_max = X_train_stats.get("max", {}).get(fn, t_mean + 3 * t_std)
                clip_lo = t_min - 2 * t_std
                clip_hi = t_max + 2 * t_std
                median_fallback = X_train_stats.get("median", X_train_stats.get("mean", {})).get(fn, t_mean)
                bounds_by_row[r][fn] = (clip_lo, clip_hi, median_fallback)

        prompt = (
            "Estimate only the missing numeric values. "
            "Do not repeat the input. "
            "Return ONLY JSON of the form "
            '{"row_12":{"capacity_decay_rate":0.012},"row_25":{"resistance_proxy":1.35}}.\n'
            + "\n".join(prompt_rows)
        )

        raw_response = None
        parsed_obj: Dict[str, Dict[str, float]] | None = None

        try:
            raw_response = request_chat_completion(prompt)
            if raw_response:
                json_match = _re.search(r"\{.*\}", raw_response, _re.DOTALL)
                if json_match:
                    parsed = json.loads(json_match.group())
                    if isinstance(parsed, dict):
                        parsed_obj = parsed
        except Exception:
            pass

        for r in batch_rows:
            missing_cols = sorted(row_to_missing_cols[r])
            missing_fields = [feature_names[c] for c in missing_cols]
            row_key = f"row_{r}"
            row_payload = parsed_obj.get(row_key, {}) if parsed_obj else {}

            for c, fn in zip(missing_cols, missing_fields):
                clip_lo, clip_hi, median_fallback = bounds_by_row[r][fn]
                parsed_value = None
                clipped_value = median_fallback
                confidence = 0.3

                hit = None
                if isinstance(row_payload, dict):
                    for key in (fn, fn.lower(), fn.upper()):
                        if key in row_payload:
                            hit = row_payload[key]
                            break
                if hit is not None:
                    try:
                        val = float(hit)
                        parsed_value = val
                        clipped_value = float(np.clip(val, clip_lo, clip_hi))
                        confidence = 0.7
                    except Exception:
                        pass

                X_out[r, c] = clipped_value
                tracking.append({
                    "row": r, "col": c, "field_name": fn,
                    "raw_response": raw_response,
                    "parsed_value": parsed_value,
                    "clipped_value": clipped_value,
                    "confidence": confidence,
                    "source": f"llm_{llm_model}",
                })

    return X_out, tracking


# ---------------------------------------------------------------------------
# 3. LLM-based imputation (for structured *metadata* fields only — audit side)
# ---------------------------------------------------------------------------

# Keep backwards-compatible alias
def llm_impute_metadata(
    X: np.ndarray,
    evidence_package: dict,
    model: str = "phi4-mini",
    metadata_fields: Optional[List[str]] = None,
) -> tuple[np.ndarray, List[Dict[str, Any]]]:
    """Alias: delegates to ``llm_impute`` (metadata recovery for audit)."""
    return llm_impute(X, evidence_package, model, metadata_fields)


def llm_impute(
    X: np.ndarray,
    evidence_package: dict,
    model: str = "phi4-mini",
    metadata_fields: Optional[List[str]] = None,
) -> tuple[np.ndarray, List[Dict[str, Any]]]:
    """Use an LLM to impute missing structured *metadata* values.

    This is designed for fields like ``protocol``, ``bms_version``,
    ``balancing_state`` -- NOT raw numeric features (use ``deterministic_impute``
    for those).  Raw feature NaNs are filled with deterministic median first,
    then metadata gaps are filled via LLM.

    Parameters
    ----------
    X                : feature matrix (NaN entries will be median-filled first)
    evidence_package : A2A evidence package dict
    model            : Ollama model name
    metadata_fields  : which metadata keys to attempt LLM imputation on

    Returns
    -------
    X_filled : np.ndarray
    tracking : list[dict]
    """
    if metadata_fields is None:
        metadata_fields = [
            "bms_software_version",
            "balancing_state",
            "protocol_id",
        ]

    # Step 1: deterministic fill for numeric NaNs
    ref_median = np.nanmedian(X, axis=0)
    X_filled, numeric_tracking = deterministic_impute(X, method="median", reference_stats=ref_median)

    # Step 2: LLM fill for metadata fields
    llm_tracking: List[Dict[str, Any]] = []

    meta_avail = evidence_package.get("metadata_availability", {})
    missing_meta = {k: v for k, v in meta_avail.items()
                    if v in ("unavailable", "unknown", None, "")}
    if not missing_meta:
        return X_filled, numeric_tracking + llm_tracking

    # Build prompt
    soh = evidence_package.get("capacity_soh", "?")
    vehicle = evidence_package.get("input_segment_metadata", {}).get("vehicle_id", "?")
    mileage = evidence_package.get("input_segment_metadata", {}).get("mileage_km", "?")
    protocol = evidence_package.get("protocol_binding", {}).get("protocol_id", "?")

    prompt = (
        f"You are a battery diagnostics expert. A vehicle report is missing "
        f"some metadata fields. Based on the available evidence, infer plausible "
        f"values.\n\n"
        f"Vehicle: {vehicle}\n"
        f"Mileage: {mileage} km\n"
        f"SOH: {soh}\n"
        f"Protocol: {protocol}\n\n"
        f"Missing fields: {list(missing_meta.keys())}\n\n"
        f"For each missing field, respond with ONLY a JSON object mapping "
        f"field names to your best guess values. Example:\n"
        f'{{"bms_software_version": "v3.2.1", "balancing_state": "passive"}}\n'
    )

    try:
        backend = os.environ.get("BATTERYCLAW_LLM_BACKEND", "openai")
        llm_model = os.environ.get("BATTERYCLAW_LLM_MODEL", model)
        base_url = os.environ.get("OPENAI_BASE_URL", "http://localhost:11434/v1")
        api_key = os.environ.get("OPENAI_API_KEY", "ollama")

        from openai import OpenAI
        client = OpenAI(base_url=base_url, api_key=api_key)
        resp = client.chat.completions.create(
            model=llm_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=256,
        )
        raw_text = resp.choices[0].message.content.strip()

        # Parse JSON from response
        import json, re
        json_match = re.search(r"\{.*\}", raw_text, re.DOTALL)
        if json_match:
            inferred = json.loads(json_match.group())
        else:
            inferred = {}

        for field_name in missing_meta:
            if field_name in inferred and inferred[field_name]:
                llm_tracking.append({
                    "row": -1,
                    "col": -1,
                    "field_name": field_name,
                    "imputed_value": str(inferred[field_name]),
                    "confidence": 0.5,
                    "source": f"llm_{llm_model}",
                })
            else:
                llm_tracking.append({
                    "row": -1,
                    "col": -1,
                    "field_name": field_name,
                    "imputed_value": "unknown",
                    "confidence": 0.1,
                    "source": "llm_no_answer",
                })
    except Exception as e:
        warnings.warn(f"LLM imputation failed ({e}); metadata fields left as-is.")
        for field_name in missing_meta:
            llm_tracking.append({
                "row": -1,
                "col": -1,
                "field_name": field_name,
                "imputed_value": "unknown",
                "confidence": 0.0,
                "source": f"llm_error: {e}",
            })

    return X_filled, numeric_tracking + llm_tracking
