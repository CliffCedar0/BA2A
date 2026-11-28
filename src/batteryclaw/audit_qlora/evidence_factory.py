from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import RandomForestRegressor

from .canonical import canonical_bytes, sha256_bytes, sha256_file, write_json_atomic
from .lu_source_adapter import FEATURE_NAMES_RAW, FEATURE_NAMES_SABER, MECH_FEATURE_NAMES


PRESELECTOR_PARAMS = {
    "n_estimators": 300,
    "max_depth": 10,
    "random_state": 42,
    "n_jobs": 1,
}

BACKBONE_PARAMS = {
    "n_estimators": 500,
    "max_depth": 12,
    "min_samples_leaf": 2,
    "min_samples_split": 4,
    "random_state": 42,
    "n_jobs": 1,
}


@dataclass
class EvidenceFactory:
    frozen_run_timestamp: str
    preselector_params: dict[str, Any] = field(default_factory=lambda: dict(PRESELECTOR_PARAMS))
    backbone_params: dict[str, Any] = field(default_factory=lambda: dict(BACKBONE_PARAMS))
    _preselector: RandomForestRegressor | None = None
    _backbone: RandomForestRegressor | None = None
    _selected_mask: np.ndarray | None = None
    _calibration_residual_std: float = 0.005
    _train_max_mileage: float = 1.0
    manifest: dict[str, Any] = field(default_factory=dict)
    model_identity_hash: str = ""

    def fit(self, records: list[dict[str, Any]]) -> "EvidenceFactory":
        train_records = [record for record in records if record["split"] == "train"]
        if not train_records:
            raise ValueError("EvidenceFactory requires at least one Train record")

        train_vehicle_ids = sorted(
            {str(record["vehicle_id"]) for record in train_records},
            key=_numeric_vehicle_key,
        )
        shuffled_train_vehicle_ids = list(train_vehicle_ids)
        np.random.RandomState(42).shuffle(shuffled_train_vehicle_ids)
        fit_count = max(1, int(np.floor(0.85 * len(shuffled_train_vehicle_ids))))
        fit_vehicle_ids = shuffled_train_vehicle_ids[:fit_count]
        calibration_vehicle_ids = shuffled_train_vehicle_ids[fit_count:]
        if not calibration_vehicle_ids:
            calibration_vehicle_ids = fit_vehicle_ids[-1:]

        fit_records = [
            record for record in train_records if record["vehicle_id"] in set(fit_vehicle_ids)
        ]
        calibration_records = [
            record
            for record in train_records
            if record["vehicle_id"] in set(calibration_vehicle_ids)
        ]
        if not calibration_records:
            calibration_records = fit_records

        self._train_max_mileage = max(float(record["mileage"]) for record in train_records)

        x_fit = _hybrid_matrix(fit_records)
        y_fit = np.array([self._soh_proxy(record) for record in fit_records], dtype=float)

        self._preselector = RandomForestRegressor(**self.preselector_params)
        self._preselector.fit(x_fit, y_fit)
        importances = np.asarray(self._preselector.feature_importances_, dtype=float)
        selected_mask = importances >= 0.005
        if not selected_mask.any():
            selected_mask[int(np.argmax(importances))] = True
        self._selected_mask = selected_mask

        self._backbone = RandomForestRegressor(**self.backbone_params)
        self._backbone.fit(x_fit[:, selected_mask], y_fit)

        x_cal = _hybrid_matrix(calibration_records)
        y_cal = np.array([self._soh_proxy(record) for record in calibration_records], dtype=float)
        residuals = y_cal - self._backbone.predict(x_cal[:, selected_mask])
        self._calibration_residual_std = max(0.005, float(np.std(residuals)))

        fleet_mileage = [float(record["mileage"]) for record in train_records]
        split_counts = Counter(str(record["split"]) for record in records)
        self.manifest = {
            "schema_version": "audit-qlora-evidence-factory/v1",
            "train_vehicle_ids_numeric": train_vehicle_ids,
            "shuffled_train_vehicle_ids": shuffled_train_vehicle_ids,
            "fit_vehicle_ids": fit_vehicle_ids,
            "calibration_vehicle_ids": calibration_vehicle_ids,
            "fit_vehicle_count": len(fit_vehicle_ids),
            "calibration_vehicle_count": len(calibration_vehicle_ids),
            "train_max_mileage": self._train_max_mileage,
            "split_counts_seen": dict(sorted(split_counts.items())),
            "preselector_params": dict(self.preselector_params),
            "backbone_params": dict(self.backbone_params),
            "feature_names_raw": list(FEATURE_NAMES_RAW),
            "feature_names_saber": list(FEATURE_NAMES_SABER),
            "mech_feature_names": list(MECH_FEATURE_NAMES),
            "selected_feature_mask": [bool(value) for value in selected_mask.tolist()],
            "selected_feature_names": [
                name for name, keep in zip(_HYBRID_FEATURE_NAMES, selected_mask) if keep
            ],
            "calibration_residual_std": self._calibration_residual_std,
            "fleet_statistics": {
                "source_split": "train",
                "vehicle_count": len(train_vehicle_ids),
                "record_count": len(train_records),
                "max_mileage": self._train_max_mileage,
                "mean_mileage": float(np.mean(fleet_mileage)),
            },
        }
        self.model_identity_hash = sha256_bytes(canonical_bytes(self.manifest))
        self.manifest["model_identity_hash"] = self.model_identity_hash
        return self

    def create_evidence(self, record: dict[str, Any]) -> dict[str, Any]:
        if self._backbone is None or self._selected_mask is None:
            raise RuntimeError("EvidenceFactory must be fit before creating evidence")

        features = _feature_dict(record)
        x = _hybrid_matrix([record])
        tree_predictions = np.array(
            [
                tree.predict(x[:, self._selected_mask])[0]
                for tree in self._backbone.estimators_
            ],
            dtype=float,
        )
        soh = float(np.clip(tree_predictions.mean(), 0.5, 1.0))
        uncertainty = max(self._calibration_residual_std, float(tree_predictions.std()), 0.005)
        quality_flags = _quality_flags(features)
        references = [
            {
                "reference_id": f"raw.{name}",
                "field_path": f"/raw_features/{name}",
                "value": round(float(features[name]), 6),
            }
            for name in FEATURE_NAMES_RAW
        ]
        references.append(
            {
                "reference_id": "raw.capacity_soh",
                "field_path": "/raw_features/capacity_soh",
                "value": round(soh, 6),
            }
        )
        return {
            "schema_version": "audit-qlora-evidence/v1",
            "parent_id": record["parent_id"],
            "variant_id": record.get("variant_id", "clean"),
            "split": record["split"],
            "model_identity_hash": self.model_identity_hash,
            "capacity_soh": round(soh, 6),
            "prediction_interval": [
                round(max(0.0, soh - uncertainty), 6),
                round(min(1.0, soh + uncertainty), 6),
            ],
            "target_label": {
                "name": "soh_proxy",
                "label_type": "train_fitted_proxy",
                "ground_truth": False,
            },
            "input_segment_metadata": {
                "vehicle_id": record["vehicle_id"],
                "assessment_timestamp": self.frozen_run_timestamp,
                "mileage_km": float(record["mileage"]),
            },
            "raw_features": {
                **{
                    name: round(float(features[name]), 6)
                    for name in FEATURE_NAMES_RAW
                },
                "capacity_soh": round(soh, 6),
            },
            "mechanism_model_outputs": {
                name: round(float(features[name]), 6) for name in MECH_FEATURE_NAMES
            },
            "visible_field_presence_bitmap": {
                name: {
                    "present": True,
                    "is_null": False,
                }
                for name in FEATURE_NAMES_RAW
            }
            | {"capacity_soh": {"present": True, "is_null": False}},
            "evidence_references": references,
            "quality_flags": quality_flags,
            "uncertainty": {
                "total": round(float(uncertainty), 6),
                "source": "rf_saber_tree_spread_plus_train_calibration",
            },
        }

    def save(self, output_dir) -> dict[str, Any]:
        if self._backbone is None or self._preselector is None or self._selected_mask is None:
            raise RuntimeError("EvidenceFactory must be fit before saving")
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        model_path = output_dir / "rf_saber_model.joblib"
        joblib.dump(
            {
                "preselector": self._preselector,
                "backbone": self._backbone,
                "selected_mask": self._selected_mask,
            },
            model_path,
        )
        saved_manifest = dict(self.manifest)
        saved_manifest["model_joblib_sha256"] = sha256_file(model_path)
        write_json_atomic(output_dir / "evidence_factory_manifest.json", saved_manifest)
        return saved_manifest

    @classmethod
    def load(
        cls,
        input_dir: Path,
        *,
        frozen_run_timestamp: str,
    ) -> "EvidenceFactory":
        input_dir = Path(input_dir)
        manifest_path = input_dir / "evidence_factory_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        model_path = input_dir / "rf_saber_model.joblib"
        actual_model_sha256 = sha256_file(model_path)
        expected_model_sha256 = manifest.get("model_joblib_sha256")
        if actual_model_sha256 != expected_model_sha256:
            raise ValueError(
                "evidence factory model sha256 mismatch: "
                f"expected {expected_model_sha256}, got {actual_model_sha256}"
            )
        payload = joblib.load(model_path)
        factory = cls(frozen_run_timestamp=frozen_run_timestamp)
        factory._preselector = payload["preselector"]
        factory._backbone = payload["backbone"]
        factory._selected_mask = np.asarray(payload["selected_mask"], dtype=bool)
        factory._calibration_residual_std = float(
            manifest["calibration_residual_std"]
        )
        factory._train_max_mileage = float(manifest["train_max_mileage"])
        factory.model_identity_hash = str(manifest["model_identity_hash"])
        factory.manifest = manifest
        return factory

    def _soh_proxy(self, record: dict[str, Any]) -> float:
        raw = np.asarray(record["raw_features"], dtype=float)
        mileage = float(record["mileage"])
        label = int(record.get("label", 0))
        imb = float(raw[13])
        cap = float(raw[14])
        return max(
            0.5,
            min(
                1.0,
                1.0
                - (mileage / self._train_max_mileage) * 0.15
                - min(imb, 0.2) * 1.5
                - label * 0.10
                + min(cap, 5) / 5 * 0.05,
            ),
        )


def _hybrid_matrix(records: list[dict[str, Any]]) -> np.ndarray:
    rows = []
    for record in records:
        raw = np.asarray(record["raw_features"], dtype=float)
        saber = np.asarray(record["saber_features"], dtype=float)
        rows.append(np.concatenate([raw, saber[-len(MECH_FEATURE_NAMES) :]]))
    return np.asarray(rows, dtype=float)


def _feature_dict(record: dict[str, Any]) -> dict[str, float]:
    raw = np.asarray(record["raw_features"], dtype=float)
    saber = np.asarray(record["saber_features"], dtype=float)
    values = dict(zip(FEATURE_NAMES_RAW, raw))
    values.update(dict(zip(MECH_FEATURE_NAMES, saber[-len(MECH_FEATURE_NAMES) :])))
    return {key: float(value) for key, value in values.items()}


def _quality_flags(features: dict[str, float]) -> list[str]:
    flags = []
    if features["max_cell_imbalance_v"] > 0.05:
        flags.append("high_cell_imbalance")
    if features["soc_delta"] < 20.0:
        flags.append("short_charge_segment")
    if features["mean_probe_temp_c"] > 35.0:
        flags.append("high_temperature")
    return flags


def _numeric_vehicle_key(vehicle_id: str) -> tuple[str, int, str]:
    prefix = vehicle_id.rstrip("0123456789")
    suffix = vehicle_id[len(prefix) :]
    if suffix:
        return (prefix, int(suffix), vehicle_id)
    return (vehicle_id, -1, vehicle_id)


_HYBRID_FEATURE_NAMES = list(FEATURE_NAMES_RAW) + list(MECH_FEATURE_NAMES)
