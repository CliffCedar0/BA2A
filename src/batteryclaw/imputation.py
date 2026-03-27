"""Missing data recovery: deterministic (median) and LLM-based imputation."""
from __future__ import annotations

import os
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
    model: str = "qwen3:8b",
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

    # Determine which (row, col) pairs need LLM recovery
    cells_to_recover = []
    for c in eligible_col_idx:
        rows_masked = np.where(missing_mask[:, c])[0]
        for r in rows_masked:
            cells_to_recover.append((int(r), int(c)))

    if not cells_to_recover:
        return X_out, tracking

    # LLM client setup
    backend = os.environ.get("BATTERYCLAW_LLM_BACKEND", "openai")
    llm_model = os.environ.get("BATTERYCLAW_LLM_MODEL", model)
    base_url = os.environ.get("OPENAI_BASE_URL", "http://localhost:11434/v1")
    api_key = os.environ.get("OPENAI_API_KEY", "ollama")

    try:
        from openai import OpenAI
        client = OpenAI(base_url=base_url, api_key=api_key)
    except Exception as e:
        warnings.warn(f"LLM feature imputation: cannot create client ({e}); "
                      "falling back to median for all eligible cells.")
        for r, c in cells_to_recover:
            fn = feature_names[c]
            med = X_train_stats.get("median", X_train_stats.get("mean", {})).get(fn, 0.0)
            X_out[r, c] = med
            tracking.append({
                "row": r, "col": c, "field_name": fn,
                "raw_response": None, "parsed_value": None,
                "clipped_value": float(med), "confidence": 0.3,
                "source": "llm_fallback_median",
            })
        return X_out, tracking

    import json as _json
    import re as _re

    for r, c in cells_to_recover:
        fn = feature_names[c]

        # Build context from the same row
        context_parts = []
        for j, fname in enumerate(feature_names):
            if j != c:
                context_parts.append(f"{fname}={X_out[r, j]:.4f}")
        context_str = ", ".join(context_parts[:10])  # cap to keep prompt short

        prompt = (
            f"Given battery segment with {context_str}. "
            f"The {fn} is missing. Estimate it as a float. "
            f"Only output JSON: {{\"value\": <number>}}"
        )

        # Clipping bounds: [train_min - 2*std, train_max + 2*std]
        t_mean = X_train_stats.get("mean", {}).get(fn, 0.0)
        t_std = X_train_stats.get("std", {}).get(fn, 1.0)
        t_min = X_train_stats.get("min", {}).get(fn, t_mean - 3 * t_std)
        t_max = X_train_stats.get("max", {}).get(fn, t_mean + 3 * t_std)
        clip_lo = t_min - 2 * t_std
        clip_hi = t_max + 2 * t_std
        median_fallback = X_train_stats.get("median", X_train_stats.get("mean", {})).get(fn, t_mean)

        raw_response = None
        parsed_value = None
        clipped_value = median_fallback
        confidence = 0.3  # default (fallback)

        try:
            resp = client.chat.completions.create(
                model=llm_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                max_tokens=128,
            )
            raw_response = resp.choices[0].message.content.strip()

            # Parse JSON
            json_match = _re.search(r"\{.*?\}", raw_response, _re.DOTALL)
            if json_match:
                parsed = _json.loads(json_match.group())
                val = float(parsed.get("value", parsed.get("v", median_fallback)))
                parsed_value = val
                clipped_value = float(np.clip(val, clip_lo, clip_hi))
                confidence = 0.7
            else:
                # Try to find a bare number
                num_match = _re.search(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", raw_response)
                if num_match:
                    val = float(num_match.group())
                    parsed_value = val
                    clipped_value = float(np.clip(val, clip_lo, clip_hi))
                    confidence = 0.5
        except Exception:
            pass  # keep median fallback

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
    model: str = "qwen3:8b",
    metadata_fields: Optional[List[str]] = None,
) -> tuple[np.ndarray, List[Dict[str, Any]]]:
    """Alias: delegates to ``llm_impute`` (metadata recovery for audit)."""
    return llm_impute(X, evidence_package, model, metadata_fields)


def llm_impute(
    X: np.ndarray,
    evidence_package: dict,
    model: str = "qwen3:8b",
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
