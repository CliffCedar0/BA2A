"""Ablation V2 visualization: MMD + CORAL domain adaptation study."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

BASE = Path(__file__).resolve().parent.parent / "results/current_output2/ablation_v2"
OUT  = BASE / "figures"
OUT.mkdir(exist_ok=True)

VARIANTS = ["no_mmd_no_coral", "mmd_only", "coral_only", "mmd_and_coral"]
LABELS   = ["Baseline\n(No MMD, No CORAL)", "MMD Only", "CORAL Only", "MMD + CORAL\n(Full)"]
COLORS   = ["#cccccc", "#4e9af1", "#f1914e", "#2ca02c"]

SABER_MODELS = [
    "SVR (SABER)",
    "Random Forest (SABER)",
    "GB (SABER)",
    "GPR (SABER)",
    "LSTM (SABER)",
    "XGB (SABER)",
]
SHORT_NAMES = ["SVR", "RF", "GB", "GPR", "LSTM", "XGB"]

# ── Load data ──────────────────────────────────────────────────────────────
data = {}
for v in VARIANTS:
    d = json.load(open(BASE / v / "baticm_cross_dataset_results.json"))
    cred = json.load(open(BASE / v / "summary/baticm_conditional_process_credibility_summary.json"))
    adm  = json.load(open(BASE / v / "summary/baticm_audit_admissibility_summary.json"))
    data[v] = {
        "results": d.get("results", {}),
        "coral_results": d.get("coral_results") or {},
        "mmd": d.get("mmd_domain_shift") or {},
        "coral": d.get("coral_alignment") or {},
        "flags": d.get("ablation_flags", {}),
        "cred": cred,
        "adm": adm,
    }


fig = plt.figure(figsize=(18, 14))
fig.patch.set_facecolor("#f8f9fa")

# ── Figure title ──────────────────────────────────────────────────────────
fig.suptitle(
    "Ablation Study V2: MMD + CORAL Domain Adaptation\n"
    "Lu Source → BatICM Target  |  N=1000 segments",
    fontsize=15, fontweight="bold", y=0.98,
)

gs = fig.add_gridspec(2, 3, hspace=0.42, wspace=0.38,
                      left=0.07, right=0.97, top=0.91, bottom=0.06)

# ══════════════════════════════════════════════════════════════════════════
# PANEL 1 (top-left): MMD distance before / after CORAL
# ══════════════════════════════════════════════════════════════════════════
ax1 = fig.add_subplot(gs[0, 0])
ax1.set_facecolor("white")

mmd_before = [
    0.0,                                              # no_mmd_no_coral
    data["mmd_only"]["mmd"]["mmd_distance"],         # mmd_only
    data["coral_only"]["coral"].get("mmd_before", 0),# coral_only
    data["mmd_and_coral"]["coral"].get("mmd_before", 0),
]
mmd_after = [
    0.0,
    data["mmd_only"]["mmd"]["mmd_distance"],         # MMD only: no CORAL, stays same
    data["coral_only"]["coral"].get("mmd_after", 0),
    data["mmd_and_coral"]["coral"].get("mmd_after", 0),
]

x = np.arange(4)
w = 0.35
bars_b = ax1.bar(x - w/2, mmd_before, w, label="MMD (before CORAL)", color="#4e9af1", alpha=0.85, edgecolor="white")
bars_a = ax1.bar(x + w/2, mmd_after,  w, label="MMD (after CORAL)",  color="#2ca02c", alpha=0.85, edgecolor="white")

# Threshold lines
ax1.axhline(0.5, color="#f1914e", lw=1.4, ls="--", label="Alert threshold (0.5)")
ax1.axhline(0.8, color="#d62728", lw=1.4, ls=":",  label="Severe threshold (0.8)")

# Annotate reduction
for i, (b, a) in enumerate(zip(mmd_before, mmd_after)):
    if b > 0 and a < b:
        pct = (b - a) / b * 100
        ax1.annotate(f"−{pct:.0f}%", xy=(i + w/2, a + 0.01),
                     ha="center", fontsize=8, color="#2ca02c", fontweight="bold")

ax1.set_xticks(x)
ax1.set_xticklabels(["Baseline", "MMD\nOnly", "CORAL\nOnly", "MMD+\nCORAL"], fontsize=9)
ax1.set_ylabel("MMD Distance", fontsize=10)
ax1.set_title("① Domain Shift (MMD Distance)", fontsize=11, fontweight="bold", pad=8)
ax1.legend(fontsize=7.5, loc="upper left")
ax1.set_ylim(0, 1.0)
ax1.grid(axis="y", alpha=0.3)
ax1.spines[["top", "right"]].set_visible(False)

# ══════════════════════════════════════════════════════════════════════════
# PANEL 2 (top-center): Epistemic inflation factor
# ══════════════════════════════════════════════════════════════════════════
ax2 = fig.add_subplot(gs[0, 1])
ax2.set_facecolor("white")

# MMD inflation (pre-CORAL)
inflation_mmd = [
    1.0,
    data["mmd_only"]["mmd"].get("uncertainty_inflation", 1.0),
    1.0,                                                              # CORAL only: MMD skipped
    data["mmd_and_coral"]["mmd"].get("uncertainty_inflation", 1.0),
]
# Post-CORAL inflation (estimated from mmd_after)
def _inflation(mmd_dist):
    # mirrors generalization.inflation_factor_from_mmd
    alpha = 1.5
    return round(1.0 + alpha * float(mmd_dist), 4)

inflation_post = [
    1.0,
    data["mmd_only"]["mmd"].get("uncertainty_inflation", 1.0),  # no CORAL
    _inflation(data["coral_only"]["coral"].get("mmd_after", 0)),
    _inflation(data["mmd_and_coral"]["coral"].get("mmd_after", 0)),
]

bars_inf_pre  = ax2.bar(x - w/2, inflation_mmd,  w, label="Inflation (pre-CORAL)",  color="#f1914e", alpha=0.85, edgecolor="white")
bars_inf_post = ax2.bar(x + w/2, inflation_post, w, label="Inflation (post-CORAL)", color="#2ca02c", alpha=0.85, edgecolor="white")
ax2.axhline(1.0, color="#aaaaaa", lw=1.2, ls="--")

for bar in bars_inf_pre:
    h = bar.get_height()
    if h > 1.05:
        ax2.text(bar.get_x() + bar.get_width()/2, h + 0.02, f"{h:.2f}×",
                 ha="center", fontsize=8, color="#f1914e", fontweight="bold")
for bar in bars_inf_post:
    h = bar.get_height()
    ax2.text(bar.get_x() + bar.get_width()/2, h + 0.02, f"{h:.2f}×",
             ha="center", fontsize=8, color="#2ca02c", fontweight="bold")

ax2.set_xticks(x)
ax2.set_xticklabels(["Baseline", "MMD\nOnly", "CORAL\nOnly", "MMD+\nCORAL"], fontsize=9)
ax2.set_ylabel("Epistemic Inflation Factor", fontsize=10)
ax2.set_title("② Epistemic Uncertainty Inflation", fontsize=11, fontweight="bold", pad=8)
ax2.legend(fontsize=7.5)
ax2.set_ylim(0, 3.0)
ax2.grid(axis="y", alpha=0.3)
ax2.spines[["top", "right"]].set_visible(False)

# ══════════════════════════════════════════════════════════════════════════
# PANEL 3 (top-right): Perception credibility across variants
# ══════════════════════════════════════════════════════════════════════════
ax3 = fig.add_subplot(gs[0, 2])
ax3.set_facecolor("white")

cred_keys = ["perception", "computation", "overall"]
cred_labels = ["Perception", "Computation", "Overall"]
cred_colors = ["#4e9af1", "#f1914e", "#2ca02c"]

cred_vals = {
    "perception":  [data[v]["cred"].get("mean_perception_credibility", 0) for v in VARIANTS],
    "computation": [data[v]["cred"].get("mean_computation_credibility", 0) for v in VARIANTS],
    "overall":     [data[v]["cred"].get("mean_overall_credibility", 0) for v in VARIANTS],
}

x4 = np.arange(4)
w3 = 0.22
offsets = [-w3, 0, w3]
for (key, label, color), offset in zip(zip(cred_keys, cred_labels, cred_colors), offsets):
    vals = cred_vals[key]
    bars = ax3.bar(x4 + offset, vals, w3, label=label, color=color, alpha=0.85, edgecolor="white")

ax3.set_xticks(x4)
ax3.set_xticklabels(["Baseline", "MMD\nOnly", "CORAL\nOnly", "MMD+\nCORAL"], fontsize=9)
ax3.set_ylabel("Credibility Score", fontsize=10)
ax3.set_ylim(0, 1.05)
ax3.set_title("③ Process Credibility Scores", fontsize=11, fontweight="bold", pad=8)
ax3.legend(fontsize=8)
ax3.axhline(0.7, color="#888888", lw=1.0, ls="--", alpha=0.6)
ax3.grid(axis="y", alpha=0.3)
ax3.spines[["top", "right"]].set_visible(False)

# ══════════════════════════════════════════════════════════════════════════
# PANEL 4 (bottom-left + center): SOH std heatmap across models × variants
# ══════════════════════════════════════════════════════════════════════════
ax4 = fig.add_subplot(gs[1, :2])
ax4.set_facecolor("white")

# Build matrix: rows=models, cols=[baseline, mmd_only, coral_only(after), mmd_and_coral(after)]
std_matrix = np.zeros((len(SABER_MODELS), 4))
mean_matrix = np.zeros((len(SABER_MODELS), 4))

for j, v in enumerate(VARIANTS):
    coral_res = data[v]["coral_results"]
    orig_res  = data[v]["results"]
    for i, m in enumerate(SABER_MODELS):
        if coral_res and m in coral_res:
            std_matrix[i, j]  = coral_res[m]["soh_std"]
            mean_matrix[i, j] = coral_res[m]["soh_mean"]
        elif m in orig_res:
            std_matrix[i, j]  = orig_res[m]["soh_std"]
            mean_matrix[i, j] = orig_res[m]["soh_mean"]

import matplotlib.colors as mcolors
cmap = plt.cm.YlOrRd
norm = mcolors.Normalize(vmin=0, vmax=std_matrix.max() * 1.1)

im = ax4.imshow(std_matrix, cmap=cmap, norm=norm, aspect="auto")

# Annotate cells with std + mean
for i in range(len(SABER_MODELS)):
    for j in range(4):
        std_v  = std_matrix[i, j]
        mean_v = mean_matrix[i, j]
        text_color = "white" if std_v > std_matrix.max() * 0.6 else "black"
        ax4.text(j, i, f"σ={std_v:.3f}\nμ={mean_v:.3f}",
                 ha="center", va="center", fontsize=8,
                 color=text_color, fontweight="normal")

col_labels = ["Baseline\n(No Adapt.)", "MMD Only\n(detect)", "CORAL Only\n(align)", "MMD+CORAL\n(detect+align)"]
ax4.set_xticks(range(4))
ax4.set_xticklabels(col_labels, fontsize=9)
ax4.set_yticks(range(len(SABER_MODELS)))
ax4.set_yticklabels(SHORT_NAMES, fontsize=9)
ax4.set_title("④ SOH Prediction Distribution Heatmap (σ=std, μ=mean)  —  SABER Models × Ablation Variant",
              fontsize=11, fontweight="bold", pad=8)

cbar = fig.colorbar(im, ax=ax4, shrink=0.8, pad=0.02)
cbar.set_label("SOH Std (prediction spread)", fontsize=9)

# Highlight CORAL columns
for j in [2, 3]:
    ax4.add_patch(plt.Rectangle((j - 0.5, -0.5), 1, len(SABER_MODELS),
                                fill=False, edgecolor="#2ca02c", lw=2.5, zorder=5))

# ══════════════════════════════════════════════════════════════════════════
# PANEL 5 (bottom-right): Summary — CORAL effect on RF (SABER)
# ══════════════════════════════════════════════════════════════════════════
ax5 = fig.add_subplot(gs[1, 2])
ax5.set_facecolor("white")

rf_model = "Random Forest (SABER)"
metrics = ["soh_mean", "soh_std", "prediction_spread"]
metric_labels = ["SOH Mean", "SOH Std", "Prediction\nSpread"]
m_colors = ["#4e9af1", "#f1914e", "#9467bd"]

baseline_vals = [data["no_mmd_no_coral"]["results"][rf_model][m] for m in metrics]
coral_vals    = [data["mmd_and_coral"]["coral_results"][rf_model][m] for m in metrics]

x5 = np.arange(len(metrics))
w5 = 0.32
b1 = ax5.bar(x5 - w5/2, baseline_vals, w5, label="Baseline", color="#cccccc", edgecolor="white")
b2 = ax5.bar(x5 + w5/2, coral_vals,    w5, label="MMD+CORAL", color="#2ca02c", alpha=0.85, edgecolor="white")

for bar, val in zip(b1, baseline_vals):
    ax5.text(bar.get_x() + bar.get_width()/2, val + 0.004, f"{val:.3f}",
             ha="center", fontsize=8, color="#555555")
for bar, val in zip(b2, coral_vals):
    ax5.text(bar.get_x() + bar.get_width()/2, val + 0.004, f"{val:.3f}",
             ha="center", fontsize=8, color="#2ca02c", fontweight="bold")

ax5.set_xticks(x5)
ax5.set_xticklabels(metric_labels, fontsize=9)
ax5.set_ylabel("Value", fontsize=10)
ax5.set_title("⑤ RF (SABER): Baseline vs MMD+CORAL", fontsize=11, fontweight="bold", pad=8)
ax5.legend(fontsize=8)
ax5.set_ylim(0, 1.15)
ax5.grid(axis="y", alpha=0.3)
ax5.spines[["top", "right"]].set_visible(False)

# ── Save ──────────────────────────────────────────────────────────────────
out_path = OUT / "ablation_v2_summary.png"
fig.savefig(out_path, dpi=150, bbox_inches="tight", facecolor=fig.get_facecolor())
print(f"Saved: {out_path}")
plt.close(fig)
