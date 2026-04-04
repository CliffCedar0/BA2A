"""SABER 3-Head Prediction Skill.

Reusable ensemble that any sklearn-compatible backbone can plug into.
The Skill handles:
  - Head A: Mechanistic Prior (Ridge on 6 battery-domain features)
  - Head B: Tabular Residual (user-provided backbone on selected hybrid features)
  - Head C: Sequence Residual (1D-CNN on raw 15 features)
  - Blender: Ridge meta-learner (trained on validation predictions ONLY)
"""
from __future__ import annotations

import numpy as np
import torch
import torch.nn as nn
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from .runtime_config import configure_torch_cpu_threads, resolve_torch_device


# ---------------------------------------------------------------------------
# Sequence CNN (Head C)
# ---------------------------------------------------------------------------

def _build_seq_cnn(n_features: int = 15) -> nn.Module:
    """Small 1D CNN treating the raw features as a 1D sequence."""
    return nn.Sequential(
        nn.Unflatten(1, (1, n_features)),
        nn.Conv1d(1, 16, 3, padding=1), nn.ReLU(), nn.BatchNorm1d(16),
        nn.Conv1d(16, 32, 3, padding=1), nn.ReLU(), nn.BatchNorm1d(32),
        nn.AdaptiveAvgPool1d(1), nn.Flatten(),
        nn.Linear(32, 16), nn.ReLU(), nn.Dropout(0.2), nn.Linear(16, 1),
    )


def _train_torch_ensemble(build_fn, X: np.ndarray, y: np.ndarray,
                           epochs: int = 150, n_ens: int = 3,
                           lr: float = 5e-4):
    """Train a small ensemble of PyTorch models. Returns (models_list, scaler)."""
    configure_torch_cpu_threads(torch)
    device = resolve_torch_device(torch)
    scaler = StandardScaler().fit(X)
    X_s = scaler.transform(X)
    models = []
    for seed in range(n_ens):
        torch.manual_seed(seed)
        np.random.seed(seed)
        m = build_fn().to(device)
        opt = torch.optim.Adam(m.parameters(), lr=lr, weight_decay=1e-4)
        X_t = torch.tensor(X_s, dtype=torch.float32, device=device)
        y_t = torch.tensor(y, dtype=torch.float32, device=device).unsqueeze(-1)
        m.train()
        for _ in range(epochs):
            opt.zero_grad()
            loss = nn.MSELoss()(m(X_t), y_t)
            loss.backward()
            opt.step()
        m.eval()
        models.append(m)
    return models, scaler


def _predict_torch_ensemble(models, scaler, X: np.ndarray):
    """Predict with a torch ensemble. Returns (mean_pred, std_pred)."""
    configure_torch_cpu_threads(torch)
    device = resolve_torch_device(torch)
    X_s = scaler.transform(X)
    X_t = torch.tensor(X_s, dtype=torch.float32, device=device)
    preds = []
    for m in models:
        m = m.to(device)
        m.eval()
        with torch.no_grad():
            p = m(X_t).squeeze(-1).detach().cpu().numpy()
            preds.append(p)
    return np.mean(preds, axis=0), np.std(preds, axis=0)


# ---------------------------------------------------------------------------
# ThreeHeadPredictionSkill
# ---------------------------------------------------------------------------

class ThreeHeadPredictionSkill:
    """SABER 3-Head Prediction Skill.

    Any sklearn-compatible backbone can be plugged in as the Tabular Head.
    The Skill handles:
      - Head A: Mechanistic Prior (Ridge on 6 battery-domain features)
      - Head B: Tabular Residual (user-provided backbone on selected hybrid features)
      - Head C: Sequence Residual (1D-CNN on raw 15 features)
      - Blender: Ridge meta-learner (trained on validation predictions ONLY)

    Usage:
        skill = ThreeHeadPredictionSkill(backbone_cls=RandomForestRegressor,
                                          backbone_params={...})
        skill.fit(X_hybrid_train, X_raw_train, X_mech_train, y_train,
                  X_hybrid_val, X_raw_val, X_mech_val, y_val,
                  selected_mask=sel_mask)
        y_pred, y_std, head_outputs = skill.predict(X_hybrid_test,
                                                     X_raw_test, X_mech_test)
    """

    def __init__(self, backbone_cls, backbone_params=None,
                 seq_epochs: int = 150, seq_lr: float = 5e-4,
                 seq_n_ens: int = 3):
        self.backbone_cls = backbone_cls
        self.backbone_params = backbone_params or {}
        self.seq_epochs = seq_epochs
        self.seq_lr = seq_lr
        self.seq_n_ens = seq_n_ens

        # Fitted state (populated by .fit())
        self._prior_model = None
        self._prior_scaler = None
        self._tab_model = None
        self._tab_scaler = None
        self._seq_models = None
        self._seq_scaler = None
        self._blender = None
        self._blend_scaler = None
        self._selected_mask = None

    # ------------------------------------------------------------------
    # fit
    # ------------------------------------------------------------------

    def fit(self, X_hybrid_train, X_raw_train, X_mech_train, y_train,
            X_hybrid_val, X_raw_val, X_mech_val, y_val,
            selected_mask):
        """Train all 3 heads + blender.

        Parameters
        ----------
        X_hybrid_train, X_hybrid_val : array (n, d_hybrid)
            Hybrid feature matrix (raw + mech).
        X_raw_train, X_raw_val : array (n, 15)
            Raw 15 features.
        X_mech_train, X_mech_val : array (n, 6)
            Mechanistic 6 features.
        y_train, y_val : array (n,)
            SOH targets.
        selected_mask : bool array (d_hybrid,)
            Feature-importance mask for the tabular head.
        """
        self._selected_mask = selected_mask

        # ── Head A: Mechanistic Prior (Ridge) ──
        self._prior_scaler = StandardScaler().fit(X_mech_train)
        self._prior_model = Ridge(alpha=1.0)
        self._prior_model.fit(self._prior_scaler.transform(X_mech_train),
                              y_train)

        prior_train = self._predict_prior(X_mech_train)
        prior_val = self._predict_prior(X_mech_val)

        # ── Head B: Tabular backbone on selected hybrid features ──
        X_sel_train = X_hybrid_train[:, selected_mask]
        X_sel_val = X_hybrid_val[:, selected_mask]

        self._tab_scaler = StandardScaler().fit(X_sel_train)
        self._tab_model = self.backbone_cls(**self.backbone_params)
        self._tab_model.fit(self._tab_scaler.transform(X_sel_train), y_train)

        tab_val = self._predict_tabular(X_sel_val)

        # ── Head C: Sequence Residual (1D CNN on raw features) ──
        residual_train = y_train - prior_train.clip(0.5, 1.0)
        n_raw_features = X_raw_train.shape[1]
        self._seq_models, self._seq_scaler = _train_torch_ensemble(
            lambda: _build_seq_cnn(n_raw_features),
            X_raw_train, residual_train,
            epochs=self.seq_epochs, n_ens=self.seq_n_ens,
            lr=self.seq_lr,
        )

        seq_res_val, _ = _predict_torch_ensemble(
            self._seq_models, self._seq_scaler, X_raw_val)
        seq_val = (prior_val + seq_res_val).clip(0.5, 1.0)

        # ── Blender: Ridge meta-learner on validation predictions ONLY ──
        X_blend = np.column_stack([prior_val, tab_val, seq_val])
        self._blend_scaler = StandardScaler().fit(X_blend)
        self._blender = Ridge(alpha=0.1)
        self._blender.fit(self._blend_scaler.transform(X_blend), y_val)

        return self

    # ------------------------------------------------------------------
    # predict
    # ------------------------------------------------------------------

    def predict(self, X_hybrid_test, X_raw_test, X_mech_test):
        """Produce blended predictions with uncertainty decomposition.

        Returns
        -------
        y_pred : array (n,)
            Blended SOH predictions.
        y_std : array (n,)
            Ensemble uncertainty (std across heads + backbone std).
        head_outputs : dict
            Contains: prior_pred, tabular_pred, sequence_pred,
            blended_pred, ensemble_uncertainty, aleatoric_uncertainty,
            epistemic_uncertainty, head_agreement.
        """
        prior_pred = self._predict_prior(X_mech_test)
        tab_pred, tab_std = self._predict_tabular_with_std(
            X_hybrid_test[:, self._selected_mask])
        seq_res, seq_std = _predict_torch_ensemble(
            self._seq_models, self._seq_scaler, X_raw_test)
        seq_pred = (prior_pred + seq_res).clip(0.5, 1.0)

        # Blended
        X_blend = np.column_stack([prior_pred, tab_pred, seq_pred])
        blended = self._blender.predict(
            self._blend_scaler.transform(X_blend)).clip(0.5, 1.0)

        # Uncertainty decomposition
        head_stack = np.column_stack([prior_pred, tab_pred, seq_pred])
        head_std = np.std(head_stack, axis=1)
        ensemble_uncertainty = np.maximum(0.005, head_std + tab_std)
        aleatoric = np.maximum(0.005, tab_std * 0.6)
        epistemic = np.maximum(0.005, tab_std * 0.4 + head_std)

        # Head agreement
        agreement = self._compute_head_agreement(head_std)

        head_outputs = {
            "prior_pred": prior_pred,
            "tabular_pred": tab_pred,
            "sequence_pred": seq_pred,
            "blended_pred": blended,
            "ensemble_uncertainty": ensemble_uncertainty,
            "aleatoric_uncertainty": aleatoric,
            "epistemic_uncertainty": epistemic,
            "head_agreement": agreement,
        }
        return blended, ensemble_uncertainty, head_outputs

    # ------------------------------------------------------------------
    # predict_heads_only (for ablation / TABLE 7)
    # ------------------------------------------------------------------

    def predict_heads_only(self, X_hybrid, X_raw, X_mech):
        """Return individual head predictions without blending.

        Returns a dict with keys: prior_pred, tabular_pred, sequence_pred.
        """
        prior = self._predict_prior(X_mech)
        tab = self._predict_tabular(X_hybrid[:, self._selected_mask])
        seq_res, _ = _predict_torch_ensemble(
            self._seq_models, self._seq_scaler, X_raw)
        seq = (prior + seq_res).clip(0.5, 1.0)
        return {
            "prior_pred": prior,
            "tabular_pred": tab,
            "sequence_pred": seq,
        }

    # ------------------------------------------------------------------
    # internal helpers
    # ------------------------------------------------------------------

    def _predict_prior(self, X_mech):
        return self._prior_model.predict(
            self._prior_scaler.transform(X_mech)).clip(0.5, 1.0)

    def _predict_tabular(self, X_sel):
        return self._tab_model.predict(
            self._tab_scaler.transform(X_sel)).clip(0.5, 1.0)

    def _predict_tabular_with_std(self, X_sel):
        """Predict with tabular backbone; estimate std if possible."""
        X_scaled = self._tab_scaler.transform(X_sel)
        pred = self._tab_model.predict(X_scaled).clip(0.5, 1.0)
        # Try to get native uncertainty
        if hasattr(self._tab_model, 'estimators_'):
            # RF / GB with tree estimators
            try:
                tree_preds = np.array([
                    t.predict(X_scaled) for t in self._tab_model.estimators_
                ])
                std = tree_preds.std(axis=0)
            except (AttributeError, TypeError):
                std = np.full(len(pred), 0.015)
        else:
            # Try GPR-style return_std
            try:
                pred_with_std, std = self._tab_model.predict(
                    X_scaled, return_std=True)
                pred = pred_with_std.clip(0.5, 1.0)
            except TypeError:
                std = np.full(len(pred), 0.015)
        return pred, std

    @staticmethod
    def _compute_head_agreement(head_std):
        """Classify head agreement per sample.

        Returns array of strings: HIGH / MEDIUM / LOW.
        """
        agreement = np.where(
            head_std < 0.02, "HIGH",
            np.where(head_std < 0.05, "MEDIUM", "LOW"))
        return agreement
