from __future__ import annotations

import importlib
import os
import pickle
from pathlib import Path

import numpy as np

from batteryclaw.audit_qlora.evidence_factory import EvidenceFactory
from batteryclaw.audit_qlora.lu_source_adapter import (
    FEATURE_NAMES_RAW,
    MECH_FEATURE_NAMES,
    extract_raw_features,
    extract_saber_features,
    load_lu_pkl,
)


def _arr(offset: float = 0.0) -> np.ndarray:
    time = np.array([0.0, 10.0, 20.0, 30.0, 40.0])
    v_pack = np.array([3.70, 3.72, 3.75, 3.77, 3.80]) + offset
    current = np.array([-20.0, -21.0, -22.0, -20.0, -19.0])
    soc = np.array([20.0, 30.0, 42.0, 55.0, 68.0])
    v_max = v_pack + 0.015
    v_min = v_pack - 0.012
    t_max = np.array([25.0, 26.0, 26.5, 27.0, 27.5])
    t_min = np.array([23.0, 24.0, 24.5, 25.0, 25.5])
    return np.column_stack([v_pack, current, soc, v_max, v_min, t_max, t_min, time])


def _record(
    index: int,
    *,
    vehicle_id: str,
    split: str,
    mileage: float,
    label: int = 0,
) -> dict[str, object]:
    arr = _arr(offset=index * 0.001)
    meta = {"car": int(vehicle_id.split("_")[1]), "mileage": mileage}
    raw = extract_raw_features(arr, meta)
    saber, protocol_meta, raw_arrays = extract_saber_features(arr, meta)
    return {
        "parent_id": f"parent-{index:03d}",
        "variant_id": "clean",
        "vehicle_id": vehicle_id,
        "split": split,
        "label": label,
        "mileage": mileage,
        "raw_features": raw,
        "saber_features": saber,
        "protocol_meta": protocol_meta,
        "raw_arrays": raw_arrays,
    }


def _records() -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for idx, vehicle_id in enumerate(["car_1", "car_2", "car_3", "car_4"]):
        records.append(
            _record(
                idx,
                vehicle_id=vehicle_id,
                split="train",
                mileage=10000.0 + idx * 1000,
                label=idx % 2,
            )
        )
    records.append(_record(4, vehicle_id="car_10", split="validation", mileage=99999.0))
    records.append(_record(5, vehicle_id="car_11", split="test", mileage=88888.0))
    return records


def test_adapter_import_has_no_environment_or_filesystem_side_effects(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    before_env = dict(os.environ)

    import batteryclaw.audit_qlora.lu_source_adapter as adapter

    importlib.reload(adapter)

    assert dict(os.environ) == before_env
    assert not (tmp_path / "results").exists()


def test_lu_pkl_loading_and_feature_equations_match_standalone_formula(
    tmp_path: Path,
) -> None:
    pkl_path = tmp_path / "sample.pkl"
    arr = _arr()
    meta = {"car": 7, "mileage": 12345.0}
    with pkl_path.open("wb") as stream:
        pickle.dump({"unused": True}, stream)
        pickle.dump(["unused"], stream)
        pickle.dump("unused", stream)
        pickle.dump((arr, meta), stream)

    loaded_arr, loaded_meta = load_lu_pkl(pkl_path)
    raw = extract_raw_features(loaded_arr, loaded_meta)
    saber, protocol_meta, raw_arrays = extract_saber_features(loaded_arr, loaded_meta)

    assert loaded_meta == meta
    assert len(FEATURE_NAMES_RAW) == 15
    assert raw[0] == 40.0
    assert raw[1] == 20.0
    assert raw[2] == 68.0
    assert raw[3] == 48.0
    assert raw[4] == 12345.0
    assert np.isclose(raw[13], 0.027)
    assert np.isclose(raw[14], abs(arr[:-1, 1]).dot(np.diff(arr[:, 7])) / 3600)
    assert saber.shape == (21,)
    assert set(MECH_FEATURE_NAMES) == {
        "capacity_decay_rate",
        "resistance_proxy",
        "charge_curve_slope",
        "voltage_trend_slope",
        "voltage_rolling_std",
        "ic_peak_height",
    }
    assert protocol_meta["protocol_id"] == "CC-CV_25C_20-80SOC"
    assert set(raw_arrays) == {
        "v_pack",
        "i_charge",
        "soc",
        "v_max",
        "v_min",
        "t_max",
        "t_min",
        "record_time",
        "dt",
    }


def test_evidence_factory_uses_only_train_records_for_fit_calibration_and_stats(
    tmp_path: Path,
) -> None:
    factory = EvidenceFactory(frozen_run_timestamp="2026-07-12T00:00:00Z")
    factory.fit(_records())

    manifest = factory.manifest
    assert manifest["train_vehicle_ids_numeric"] == ["car_1", "car_2", "car_3", "car_4"]
    assert manifest["fit_vehicle_count"] == 3
    assert manifest["calibration_vehicle_count"] == 1
    assert set(manifest["fit_vehicle_ids"]).issubset({"car_1", "car_2", "car_3", "car_4"})
    assert set(manifest["calibration_vehicle_ids"]).issubset(
        {"car_1", "car_2", "car_3", "car_4"}
    )
    assert manifest["train_max_mileage"] == 13000.0
    assert manifest["fleet_statistics"]["source_split"] == "train"
    assert manifest["fleet_statistics"]["max_mileage"] == 13000.0
    assert manifest["preselector_params"] == {
        "n_estimators": 300,
        "max_depth": 10,
        "random_state": 42,
        "n_jobs": 1,
    }
    assert manifest["backbone_params"] == {
        "n_estimators": 500,
        "max_depth": 12,
        "min_samples_leaf": 2,
        "min_samples_split": 4,
        "random_state": 42,
        "n_jobs": 1,
    }

    saved = factory.save(tmp_path)
    assert (tmp_path / "rf_saber_model.joblib").exists()
    assert saved["model_joblib_sha256"]


def test_evidence_snapshots_use_same_model_hash_timestamp_and_proxy_label() -> None:
    records = _records()
    factory = EvidenceFactory(frozen_run_timestamp="2026-07-12T00:00:00Z")
    factory.fit(records)

    validation_evidence = factory.create_evidence(records[-2])
    test_evidence = factory.create_evidence({**records[-1], "variant_id": "health_worse"})

    assert validation_evidence["model_identity_hash"] == factory.model_identity_hash
    assert test_evidence["model_identity_hash"] == factory.model_identity_hash
    assert validation_evidence["model_identity_hash"] == test_evidence["model_identity_hash"]
    assert validation_evidence["input_segment_metadata"]["assessment_timestamp"] == (
        "2026-07-12T00:00:00Z"
    )
    assert test_evidence["input_segment_metadata"]["assessment_timestamp"] == (
        "2026-07-12T00:00:00Z"
    )
    assert validation_evidence["target_label"] == {
        "name": "soh_proxy",
        "label_type": "train_fitted_proxy",
        "ground_truth": False,
    }
    assert "final_reuse_recycle_decision" not in validation_evidence
    assert "soh_proxy" not in validation_evidence["visible_field_presence_bitmap"]
    assert validation_evidence["mechanism_model_outputs"]["capacity_decay_rate"] is not None
    assert validation_evidence["raw_features"]["capacity_soh"] == (
        validation_evidence["capacity_soh"]
    )
    assert any(
        ref["reference_id"] == "raw.capacity_soh"
        for ref in validation_evidence["evidence_references"]
    )


def test_saved_factory_loads_with_identical_predictions(tmp_path: Path) -> None:
    records = _records()
    factory = EvidenceFactory(frozen_run_timestamp="2026-07-12T00:00:00Z")
    factory.fit(records)
    before = factory.create_evidence(records[-1])
    factory.save(tmp_path)

    loaded = EvidenceFactory.load(
        tmp_path,
        frozen_run_timestamp="2026-07-12T00:00:00Z",
    )
    after = loaded.create_evidence(records[-1])

    assert loaded.model_identity_hash == factory.model_identity_hash
    assert after == before
