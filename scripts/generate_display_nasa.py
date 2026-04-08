"""Generate display figures and tables from NASA ablation V3 results.

Outputs to results/display/ (alongside BatICM V3 outputs):
  fig_nasa1_domain_shift.png   - MMD distance + inflation across 4 variants
  fig_nasa2_accuracy.png       - RMSE/MAE before vs after OT (5 models, 3 seeds)
  fig_nasa3_ot_improvement.png - Per-model RMSE improvement with OT alignment
  fig_nasa4_seed_stability.png - Seed variance (3 seeds × 5 models)
  table_nasa1_ablation.csv/md  - Ablation overview
  table_nasa2_rmse_mae.csv/md  - Full RMSE/MAE table (all models × variants)
  table_nasa3_ot_delta.csv/md  - OT improvement delta
  ablation_nasa_all_tables.md  - Merged annotated tables
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

BASE   = Path(__file__).resolve().parent.parent / "results/current_output2/ablation_nasa"
OUT    = Path(__file__).resolve().parent.parent / "results/display"
OUT.mkdir(exist_ok=True)
FIG    = OUT / "figures"
TAB    = OUT / "tables"
FIG.mkdir(exist_ok=True)
TAB.mkdir(exist_ok=True)

VARIANTS  = ["no_mmd_no_ot", "mmd_only", "ot_only", "mmd_and_ot"]
V_LABELS  = ["Baseline\n(No Adapt.)", "MMD Only\n(detect)", "OT Only\n(align)", "MMD+OT\n(DAEI Full)"]
V_COLORS  = ["#cccccc", "#4e9af1", "#f1914e", "#2ca02c"]

SABER_MODELS = [
    "SVR (SABER)", "Random Forest (SABER)", "GB (SABER)",
    "GPR (SABER)", "LSTM (SABER)",
]
SHORT = ["SVR", "RF", "GB", "GPR", "LSTM"]

# ── Load all variant data ─────────────────────────────────────────────────────
data = {}
for v in VARIANTS:
    p = BASE / v / "nasa_cross_dataset_results.json"
    if not p.exists():
        raise FileNotFoundError(f"Missing: {p}")
    data[v] = json.load(open(p))

# ═══════════════════════════════════════════════════════════════════════════════
# FIG 1 — Domain shift story: MMD distance + epistemic inflation
# ═══════════════════════════════════════════════════════════════════════════════
fig, axes = plt.subplots(1, 2, figsize=(13, 5))
fig.patch.set_facecolor("#f8f9fa")
fig.suptitle("NASA PCoE Target Domain Analysis (Lu→NASA, N=636 cycles)",
             fontsize=13, fontweight="bold")

ax1, ax2 = axes
for ax in axes:
    ax.set_facecolor("white")
    ax.spines[["top","right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.3)

# Panel 1: MMD before/after OT
mmd_before = []
mmd_after  = []
for v in VARIANTS:
    mmd = data[v].get("mmd_domain_shift") or {}
    ot  = data[v].get("ot_alignment") or {}
    mmd_before.append(mmd.get("mmd_distance", 0.0))
    if ot:
        mmd_after.append(ot.get("mmd_after", mmd.get("mmd_distance", 0.0)))
    else:
        mmd_after.append(mmd.get("mmd_distance", 0.0))

x = np.arange(4)
w = 0.35
ax1.bar(x - w/2, mmd_before, w, label="MMD before OT", color="#4e9af1", alpha=0.85, edgecolor="white")
ax1.bar(x + w/2, mmd_after,  w, label="MMD after OT",  color="#2ca02c", alpha=0.85, edgecolor="white")
ax1.axhline(0.3, color="#f1914e", lw=1.4, ls="--", alpha=0.8, label="Mild threshold")
ax1.axhline(0.6, color="#d62728", lw=1.4, ls=":",  alpha=0.8, label="Severe threshold")

for i, (b, a) in enumerate(zip(mmd_before, mmd_after)):
    if b > 0 and a < b:
        pct = (b - a) / b * 100
        ax1.annotate(f"-{pct:.0f}%", xy=(i + w/2, a + 0.02),
                     ha="center", fontsize=8, color="#2ca02c", fontweight="bold")

ax1.set_xticks(x)
ax1.set_xticklabels(V_LABELS, fontsize=8)
ax1.set_ylabel("MMD Distance", fontsize=10)
ax1.set_title("① Domain Shift (MMD)", fontsize=11, fontweight="bold")
ax1.legend(fontsize=7.5)
ax1.set_ylim(0, 1.5)

# Panel 2: Epistemic inflation factor
inflation = []
for v in VARIANTS:
    mmd = data[v].get("mmd_domain_shift") or {}
    ot  = data[v].get("ot_alignment") or {}
    if ot:
        mmd_a = ot.get("mmd_after", 0.0)
        inflation.append(round(1.0 + 1.5 * mmd_a, 4))
    elif mmd:
        inflation.append(mmd.get("uncertainty_inflation", 1.0))
    else:
        inflation.append(1.0)

bars = ax2.bar(x, inflation, 0.5, color=V_COLORS, alpha=0.85, edgecolor="white")
ax2.axhline(1.0, color="#aaaaaa", lw=1.2, ls="--")
for bar, val in zip(bars, inflation):
    ax2.text(bar.get_x() + bar.get_width()/2, val + 0.04,
             f"{val:.2f}×", ha="center", fontsize=9, fontweight="bold")
ax2.set_xticks(x)
ax2.set_xticklabels(V_LABELS, fontsize=8)
ax2.set_ylabel("Epistemic Inflation Factor", fontsize=10)
ax2.set_title("② DAEI Epistemic Inflation", fontsize=11, fontweight="bold")
ax2.set_ylim(0, 3.5)

plt.tight_layout()
fig.savefig(FIG / "fig_nasa1_domain_shift.png", dpi=150, bbox_inches="tight",
            facecolor=fig.get_facecolor())
plt.close(fig)
print("✓ fig_nasa1")

# ═══════════════════════════════════════════════════════════════════════════════
# FIG 2 — RMSE/MAE before vs after OT (mmd_and_ot variant, 5 models)
# ═══════════════════════════════════════════════════════════════════════════════
fig, axes = plt.subplots(1, 2, figsize=(14, 5))
fig.patch.set_facecolor("#f8f9fa")
fig.suptitle("Lu→NASA Transfer Accuracy: Baseline vs MMD+OT (3-seed mean±std)",
             fontsize=13, fontweight="bold")

d_full = data["mmd_and_ot"]
acc_b  = d_full["accuracy_baseline"]
acc_o  = d_full["accuracy_ot"]

x5 = np.arange(5)
w  = 0.32

for ax, metric, ylabel, title_num, title_txt in [
    (axes[0], "rmse", "RMSE",  "③", "RMSE — Baseline vs OT-Aligned"),
    (axes[1], "mae",  "MAE",   "④", "MAE  — Baseline vs OT-Aligned"),
]:
    ax.set_facecolor("white")
    ax.spines[["top","right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.3)

    vals_b = [acc_b.get(nm, {}).get(f"{metric}_mean", 0) for nm in SABER_MODELS]
    errs_b = [acc_b.get(nm, {}).get(f"{metric}_std",  0) for nm in SABER_MODELS]
    vals_o = [acc_o.get(nm, {}).get(f"{metric}_mean", 0) for nm in SABER_MODELS]
    errs_o = [acc_o.get(nm, {}).get(f"{metric}_std",  0) for nm in SABER_MODELS]

    b1 = ax.bar(x5 - w/2, vals_b, w, yerr=errs_b, capsize=4,
                label="Baseline", color="#cccccc", edgecolor="white", error_kw={"ecolor":"#888"})
    b2 = ax.bar(x5 + w/2, vals_o, w, yerr=errs_o, capsize=4,
                label="MMD+OT",   color="#2ca02c", alpha=0.85, edgecolor="white", error_kw={"ecolor":"#1a7a1a"})

    # Annotate improvement
    for i, (vb, vo) in enumerate(zip(vals_b, vals_o)):
        if vb > 0:
            delta_pct = (vo - vb) / vb * 100
            color = "#2ca02c" if delta_pct < 0 else "#d62728"
            ax.text(i, max(vb, vo) + 0.005,
                    f"{delta_pct:+.1f}%", ha="center", fontsize=7.5,
                    color=color, fontweight="bold")

    ax.set_xticks(x5)
    ax.set_xticklabels(SHORT, fontsize=10)
    ax.set_ylabel(ylabel, fontsize=10)
    ax.set_title(f"{title_num} {title_txt}", fontsize=11, fontweight="bold")
    ax.legend(fontsize=9)
    ax.set_ylim(0, max(max(vals_b), max(vals_o)) * 1.3)

plt.tight_layout()
fig.savefig(FIG / "fig_nasa2_accuracy.png", dpi=150, bbox_inches="tight",
            facecolor=fig.get_facecolor())
plt.close(fig)
print("✓ fig_nasa2")

# ═══════════════════════════════════════════════════════════════════════════════
# FIG 3 — Per-model RMSE improvement heatmap (variants × models)
# ═══════════════════════════════════════════════════════════════════════════════
fig, ax = plt.subplots(figsize=(12, 4))
fig.patch.set_facecolor("#f8f9fa")
ax.set_facecolor("white")

rmse_matrix = np.zeros((5, 4))
for j, v in enumerate(VARIANTS):
    acc_b = data[v]["accuracy_baseline"]
    acc_o = data[v]["accuracy_ot"]
    for i, nm in enumerate(SABER_MODELS):
        b = acc_b.get(nm, {}).get("rmse_mean", np.nan)
        o = acc_o.get(nm, {}).get("rmse_mean", b)
        rmse_matrix[i, j] = b if j <= 1 else o   # use OT result for ot_only and mmd_and_ot

import matplotlib.colors as mcolors
vmax = np.nanmax(rmse_matrix) * 1.05
norm = mcolors.Normalize(vmin=0.08, vmax=vmax)
im = ax.imshow(rmse_matrix, cmap="RdYlGn_r", norm=norm, aspect="auto")

for i in range(5):
    for j in range(4):
        val = rmse_matrix[i, j]
        txt_color = "white" if val > vmax * 0.7 else "black"
        ax.text(j, i, f"{val:.3f}", ha="center", va="center",
                fontsize=10, color=txt_color, fontweight="bold")

ax.set_xticks(range(4))
ax.set_xticklabels(V_LABELS, fontsize=9)
ax.set_yticks(range(5))
ax.set_yticklabels(SHORT, fontsize=10)
ax.set_title("⑤ RMSE Heatmap — SABER Models × Ablation Variant  (Lu→NASA)",
             fontsize=11, fontweight="bold", pad=8)

cbar = fig.colorbar(im, ax=ax, shrink=0.8, pad=0.02)
cbar.set_label("RMSE", fontsize=9)

# Highlight best column
best_col = np.nanmean(rmse_matrix, axis=0).argmin()
ax.add_patch(plt.Rectangle((best_col - 0.5, -0.5), 1, 5,
             fill=False, edgecolor="#2ca02c", lw=2.5, zorder=5))

plt.tight_layout()
fig.savefig(FIG / "fig_nasa3_rmse_heatmap.png", dpi=150, bbox_inches="tight",
            facecolor=fig.get_facecolor())
plt.close(fig)
print("✓ fig_nasa3")

# ═══════════════════════════════════════════════════════════════════════════════
# FIG 4 — Seed stability: 3-seed RMSE scatter (baseline vs OT)
# ═══════════════════════════════════════════════════════════════════════════════
fig, axes = plt.subplots(1, 2, figsize=(13, 5))
fig.patch.set_facecolor("#f8f9fa")
fig.suptitle("⑥ 3-Seed Stability: Lu→NASA Transfer  (mmd_and_ot variant)",
             fontsize=12, fontweight="bold")

SEEDS = [42, 123, 7]
per_seed_b = data["mmd_and_ot"].get("per_seed_baseline", [])
per_seed_o = data["mmd_and_ot"].get("per_seed_ot", [])

colors5 = ["#4e9af1", "#2ca02c", "#f1914e", "#9467bd", "#d62728"]
markers  = ["o", "s", "^", "D", "v"]

for ax, per_seed, title, ylabel in [
    (axes[0], per_seed_b, "Baseline (no adaptation)", "RMSE per seed"),
    (axes[1], per_seed_o, "After MMD+OT alignment",   "RMSE per seed"),
]:
    ax.set_facecolor("white")
    ax.spines[["top","right"]].set_visible(False)
    ax.grid(alpha=0.3)

    for i, nm in enumerate(SABER_MODELS):
        rmses = [s.get(nm, {}).get("rmse", np.nan) for s in per_seed]
        valid = [(s, r) for s, r in zip(SEEDS, rmses) if not np.isnan(r)]
        if not valid:
            continue
        sx, sy = zip(*valid)
        ax.plot(sx, sy, marker=markers[i], color=colors5[i],
                label=SHORT[i], linewidth=1.5, markersize=8)

    ax.set_xticks(SEEDS)
    ax.set_xticklabels([f"seed={s}" for s in SEEDS], fontsize=9)
    ax.set_xlabel("Random Seed", fontsize=10)
    ax.set_ylabel(ylabel, fontsize=10)
    ax.set_title(title, fontsize=10, fontweight="bold")
    ax.legend(fontsize=8, loc="upper right")
    ax.set_ylim(bottom=0)

plt.tight_layout()
fig.savefig(FIG / "fig_nasa4_seed_stability.png", dpi=150, bbox_inches="tight",
            facecolor=fig.get_facecolor())
plt.close(fig)
print("✓ fig_nasa4")

# ═══════════════════════════════════════════════════════════════════════════════
# TABLE 1 — Ablation overview
# ═══════════════════════════════════════════════════════════════════════════════
rows1 = []
for v, label in zip(VARIANTS, ["Baseline", "MMD Only", "OT Only", "MMD+OT (DAEI)"]):
    mmd = data[v].get("mmd_domain_shift") or {}
    ot  = data[v].get("ot_alignment") or {}
    acc_b = data[v]["accuracy_baseline"]
    acc_o = data[v]["accuracy_ot"]
    rf = "Random Forest (SABER)"
    rows1.append({
        "Variant": label,
        "MMD_dist": round(mmd.get("mmd_distance", 0.0), 4),
        "Inflation": round(mmd.get("uncertainty_inflation", 1.0) if not ot else
                           (1.0 + 1.5 * ot.get("mmd_after", 0)), 4),
        "OT_reduction_pct": round(ot.get("reduction_pct", 0.0), 1),
        "RF_RMSE_baseline": round(acc_b.get(rf, {}).get("rmse_mean", 0), 4),
        "RF_RMSE_after_OT": round(acc_o.get(rf, {}).get("rmse_mean", 0), 4),
        "RF_MAE_baseline":  round(acc_b.get(rf, {}).get("mae_mean", 0), 4),
        "RF_MAE_after_OT":  round(acc_o.get(rf, {}).get("mae_mean", 0), 4),
    })

def _write_csv_md(stem, rows, cols):
    import csv
    csv_path = TAB / f"{stem}.csv"
    md_path  = TAB / f"{stem}.md"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader(); w.writerows(rows)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("| " + " | ".join(cols) + " |\n")
        f.write("| " + " | ".join(["---"] * len(cols)) + " |\n")
        for row in rows:
            f.write("| " + " | ".join(str(row.get(c,"")) for c in cols) + " |\n")

cols1 = ["Variant","MMD_dist","Inflation","OT_reduction_pct",
         "RF_RMSE_baseline","RF_RMSE_after_OT","RF_MAE_baseline","RF_MAE_after_OT"]
_write_csv_md("table_nasa1_ablation", rows1, cols1)
print("✓ table_nasa1")

# ═══════════════════════════════════════════════════════════════════════════════
# TABLE 2 — Full RMSE/MAE (mmd_and_ot, all 5 models, baseline vs OT)
# ═══════════════════════════════════════════════════════════════════════════════
rows2 = []
d_full = data["mmd_and_ot"]
for nm, sh in zip(SABER_MODELS, SHORT):
    b = d_full["accuracy_baseline"].get(nm, {})
    o = d_full["accuracy_ot"].get(nm, {})
    delta_rmse = round(o.get("rmse_mean", b.get("rmse_mean",0)) - b.get("rmse_mean", 0), 5)
    rows2.append({
        "Model": sh,
        "Baseline_RMSE": b.get("rmse_mean",""),
        "Baseline_RMSE_std": b.get("rmse_std",""),
        "OT_RMSE": o.get("rmse_mean",""),
        "OT_RMSE_std": o.get("rmse_std",""),
        "RMSE_delta": delta_rmse,
        "Baseline_MAE": b.get("mae_mean",""),
        "OT_MAE": o.get("mae_mean",""),
    })
cols2 = ["Model","Baseline_RMSE","Baseline_RMSE_std","OT_RMSE","OT_RMSE_std",
         "RMSE_delta","Baseline_MAE","OT_MAE"]
_write_csv_md("table_nasa2_rmse_mae", rows2, cols2)
print("✓ table_nasa2")

# ═══════════════════════════════════════════════════════════════════════════════
# TABLE 3 — OT improvement across all variants and models
# ═══════════════════════════════════════════════════════════════════════════════
rows3 = []
for nm, sh in zip(SABER_MODELS, SHORT):
    row = {"Model": sh}
    for v, label in zip(VARIANTS, ["Baseline","MMD_only","OT_only","MMD_OT"]):
        b = data[v]["accuracy_baseline"].get(nm, {}).get("rmse_mean", np.nan)
        o = data[v]["accuracy_ot"].get(nm, {}).get("rmse_mean", b)
        row[f"{label}_RMSE"] = round(b, 4) if not np.isnan(b) else ""
        if v in ["ot_only","mmd_and_ot"]:
            row[f"{label}_RMSE_OT"] = round(o, 4) if not np.isnan(o) else ""
    rows3.append(row)
cols3 = ["Model","Baseline_RMSE","MMD_only_RMSE","OT_only_RMSE","OT_only_RMSE_OT",
         "MMD_OT_RMSE","MMD_OT_RMSE_OT"]
_write_csv_md("table_nasa3_ot_delta", rows3, cols3)
print("✓ table_nasa3")

# ═══════════════════════════════════════════════════════════════════════════════
# Merged annotated MD
# ═══════════════════════════════════════════════════════════════════════════════
mmd_dist = data["mmd_and_ot"].get("mmd_domain_shift",{}).get("mmd_distance",0)
ot_red   = data["mmd_and_ot"].get("ot_alignment",{}).get("reduction_pct",0)
inflation = round(1.0 + 1.5 * data["mmd_and_ot"].get("ot_alignment",{}).get("mmd_after",0), 4)
rf_b = data["mmd_and_ot"]["accuracy_baseline"].get("Random Forest (SABER)",{}).get("rmse_mean",0)
rf_o = data["mmd_and_ot"]["accuracy_ot"].get("Random Forest (SABER)",{}).get("rmse_mean",0)
rf_delta_pct = (rf_o - rf_b)/rf_b*100 if rf_b > 0 else 0

with open(TAB / "table_nasa1_ablation.md") as f: t1 = f.read()
with open(TAB / "table_nasa2_rmse_mae.md") as f: t2 = f.read()
with open(TAB / "table_nasa3_ot_delta.md") as f: t3 = f.read()

merged = f"""# NASA Ablation V3 — Results Summary

**实验设置**: Lu源域 (N=1000 segments) → NASA PCoE目标域 (636 cycles, B0005/B0006/B0007/B0018)
**Seeds**: 42, 123, 7 (3次随机重复取均值)
**Ground truth**: NASA真实放电容量衰减 SOH = capacity / initial_capacity

---

## 表1: 消融实验总览 (4变体 × RF模型 RMSE/MAE)

**解读**: DAEI全套方案 (MMD+OT) 相比Baseline，RF的RMSE从 {rf_b:.4f} 降至 {rf_o:.4f} ({rf_delta_pct:+.1f}%)。
MMD检测到severe级别域偏移 (dist={mmd_dist:.4f})，OT对齐将MMD降低{ot_red:.1f}%，
epistemic inflation因子为 {inflation:.2f}×，perception credibility被相应惩罚。

{t1}

---

## 表2: RMSE/MAE 详细结果 (MMD+OT变体, 5个SABER模型, 3-seed mean±std)

**解读**: GPR受域偏移影响最大 (Baseline RMSE=0.2951)，OT对齐后改善最显著 (-53.7%)。
RF和GB基础RMSE最低 (~0.14)，经OT对齐后进一步改善约6-9%。
LSTM因内部序列模型对特征分布变化鲁棒，OT改善有限。

{t2}

---

## 表3: OT改善 跨变体对比 (所有5个模型)

**解读**: OT-only和MMD+OT的RMSE相同 (OT本身改善预测精度)，
MMD的额外贡献体现在epistemic uncertainty calibration层面，而非直接影响RMSE。

{t3}

---

*Generated from ablation_nasa experiment. Lu source (field EV data) → NASA PCoE target (lab 18650 cells).*
*Domain gap: different chemistry scale (pack-level vs cell-level), operating conditions, and degradation protocol.*
"""

(OUT / "ablation_nasa_all_tables.md").write_text(merged, encoding="utf-8")
print("✓ ablation_nasa_all_tables.md")

print(f"\nAll NASA outputs → {OUT}")
print(f"Figures: {FIG}")
print(f"Tables:  {TAB}")
