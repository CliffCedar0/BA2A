#!/usr/bin/env python3
"""Structured Audit Result Analysis — deployment-oriented pattern discovery.

Parses structured fields from Path B audit reports and NASA cross-domain
audit results to produce:

  fig6a — Routing decision distribution (reuse/further_test/recycle)
  fig6b — Health Grade × Risk Label × Credibility Level cross-tabulation heatmap
  fig6c — Compliance gap frequency (which metadata gaps are most prevalent)
  fig6d — Source (Lu) vs Target (NASA) audit profile comparison

Usage:
    python scripts/build_audit_structured_analysis.py
"""
from __future__ import annotations

import argparse
import re
import json
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
import pandas as pd


# ── Parsing ──────────────────────────────────────────────────────────────
FIELD_PATTERNS = [
    (r'Health Grade:\s*\*{0,2}\`?([A-D])\`?\*{0,2}', 'health_grade'),
    (r'Risk Label:\s*\*{0,2}\`?(\w+)\`?\*{0,2}', 'risk_label'),
    (r'Case Type:\s*\`?([a-z_]+)\`?', 'case_type'),
    (r'Report Completeness:\s*\`?(\w+)\`?', 'completeness'),
    (r'Decision Use Level:\s*\`?([^\`\n]+?)\`?$', 'decision_use'),
    (r'Routing Decision:\s*\`?([a-z_]+)\`?', 'routing_decision'),
    (r'Capacity SOH:\s*\*{0,2}\`?([0-9.]+)\`?\*{0,2}', 'capacity_soh'),
    (r'Energy SOH:\s*\`?([0-9.]+)\`?', 'energy_soh'),
    (r'Overall Process Credibility:\s*\`?([0-9.]+)\`?', 'process_credibility'),
    (r'Overall Level:\s*\`?(\w+)\`?', 'credibility_level'),
    (r'Bottleneck Stage:\s*\`?(\w+)\`?', 'bottleneck_stage'),
    (r'Present-State.*?:\s*\`?(\w+)\`?', 'present_confidence'),
    (r'Attribution.*?:\s*\`?(\w+)\`?.*?Prognosis', 'attribution_confidence'),
    (r'Prognosis.*?:\s*\`?(\w+)\`?', 'prognosis_confidence'),
]

GAP_PATTERN = re.compile(
    r'\*\*GAP_\d+\*\*:\s*\`(\w+)\`\s*is\s*\`(unavailable|available)\`'
    r'\s*\(severity:\s*(\w+)',
    re.IGNORECASE
)

ADMISSIBILITY_PATTERN = re.compile(
    r'###\s*Audit Admissibility\s*\n-\s*Status:\s*\`?(pass|block|restricted)\`?',
    re.IGNORECASE
)


def parse_path_b_report(text: str) -> dict:
    """Extract structured fields from a Path B markdown report."""
    rec = {}
    for pattern, key in FIELD_PATTERNS:
        m = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if m:
            rec[key] = m.group(1).strip()

    # Admissibility
    m = ADMISSIBILITY_PATTERN.search(text)
    if m:
        rec['admissibility'] = m.group(1).lower()

    # Compliance gaps
    gaps = GAP_PATTERN.findall(text)
    rec['compliance_gaps'] = [(g[0], g[1], g[2]) for g in gaps]

    # Capacity SOH as float
    if 'capacity_soh' in rec:
        try:
            rec['capacity_soh_f'] = float(rec['capacity_soh'])
        except ValueError:
            pass

    # Prefer the explicit decision-card field; derive only for older reports.
    rec['routing_decision'] = rec.get('routing_decision') or derive_routing_decision(rec)

    return rec


def derive_routing_decision(rec: dict) -> str:
    """Approximate the 3-way conservative routing decision from report fields."""
    grade = rec.get('health_grade', '')
    completeness = rec.get('completeness', '')
    risk = rec.get('risk_label', '')
    admissibility = rec.get('admissibility', '')

    if admissibility == 'block':
        return 'further_test'
    if completeness == 'degraded':
        return 'further_test'
    if grade == 'D' or risk == 'HIGH':
        return 'recycle'
    if grade in ('A', 'B', 'C') and risk in ('LOW', 'MEDIUM'):
        return 'reuse'
    return 'further_test'


def load_source_reports(results_dir: Path) -> pd.DataFrame:
    """Load Path B reports from source experiment."""
    base = results_dir / "raw" / "source" / "audit_reports" / "rf_saber_path_b"
    records = []
    for fp in sorted(base.glob("*.md")):
        text = fp.read_text(encoding="utf-8")
        rec = parse_path_b_report(text)
        rec['source'] = 'Lu (Source)'
        rec['file'] = fp.name
        records.append(rec)
    return pd.DataFrame(records)


def load_nasa_reports(ablation_dir: Path) -> pd.DataFrame:
    """Load per-sample audit data from NASA cross-domain results."""
    csv_path = ablation_dir / "audit" / "summary" / "nasa_audit_admissibility_rows.csv"
    if not csv_path.exists():
        print(f"  Warning: {csv_path} not found")
        return pd.DataFrame()

    df = pd.read_csv(csv_path)
    # Also try to parse .audit.md reports if they exist
    batch_dir = ablation_dir / "audit" / "batch_run"
    records = []
    for _, row in df.iterrows():
        vid = row['vehicle_id']
        rec = {
            'admissibility': row.get('audit_admissibility_status', ''),
            'credibility_level': row.get('overall_level', ''),
            'bottleneck_stage': row.get('bottleneck_stage', ''),
            'source': 'NASA (Target)',
            'vehicle_id': vid,
        }
        # Try to parse the evidence.json for richer data
        ev_path = batch_dir / vid / f"{vid}.evidence.json"
        if ev_path.exists():
            with open(ev_path) as f:
                ep = json.load(f)
            soh = ep.get('capacity_soh') or ep.get('soh_estimate', {}).get('soh')
            if soh is not None:
                rec['capacity_soh_f'] = float(soh)
                if soh >= 0.95:
                    rec['health_grade'] = 'A'
                elif soh >= 0.85:
                    rec['health_grade'] = 'B'
                elif soh >= 0.70:
                    rec['health_grade'] = 'C'
                else:
                    rec['health_grade'] = 'D'
            unc = ep.get('uncertainty', {})
            rec['confidence_label'] = unc.get('confidence_label', '')

        # Try to parse the .audit.md for compliance gaps
        audit_md = batch_dir / vid / f"{vid}.audit.md"
        if audit_md.exists():
            text = audit_md.read_text(encoding="utf-8")
            parsed = parse_path_b_report(text)
            for k, v in parsed.items():
                if k not in rec or not rec[k]:
                    rec[k] = v

        rec['routing_decision'] = rec.get('routing_decision') or derive_routing_decision(rec)
        records.append(rec)

    return pd.DataFrame(records)


# ── Figure A: Routing Decision Distribution ──────────────────────────────
def plot_routing_decision_dist(df_src: pd.DataFrame, df_tgt: pd.DataFrame, ax):
    """Stacked horizontal bar: routing decisions for source vs target."""
    categories = ['reuse', 'further_test', 'recycle']
    colors = ['#4CAF50', '#FFC107', '#FF5722']

    datasets = [('Lu (Source)', df_src), ('NASA (Target)', df_tgt)]
    y_pos = np.arange(len(datasets))
    bar_height = 0.5

    for i, (label, df) in enumerate(datasets):
        if df.empty:
            continue
        counts = df['routing_decision'].value_counts()
        total = len(df)
        left = 0
        for cat, color in zip(categories, colors):
            n = counts.get(cat, 0)
            frac = n / total
            bar = ax.barh(i, frac, bar_height, left=left, color=color,
                          edgecolor='white', linewidth=0.8)
            if frac >= 0.08:
                ax.text(left + frac / 2, i, f"{n}\n({frac:.0%})",
                        ha='center', va='center', fontsize=8, fontweight='bold')
            left += frac

    ax.set_yticks(y_pos)
    ax.set_yticklabels([d[0] for d in datasets], fontsize=10, fontweight='bold')
    ax.set_xlim(0, 1)
    ax.set_xlabel('Fraction of Samples', fontsize=9)
    ax.set_title('A  Routing Decision Distribution', fontsize=11,
                 fontweight='bold', loc='left')

    # Legend
    handles = [mpatches.Patch(color=c, label=cat) for cat, c in zip(categories, colors)]
    ax.legend(handles=handles, fontsize=7, loc='lower right', ncol=2)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)


# ── Figure B: Health Grade × Risk Label Heatmap ─────────────────────────
def plot_grade_risk_heatmap(df: pd.DataFrame, ax, title_prefix='B'):
    """Cross-tabulation heatmap."""
    grades = ['A', 'B', 'C', 'D']
    risks = ['LOW', 'MEDIUM', 'HIGH']

    matrix = np.zeros((len(grades), len(risks)))
    for _, row in df.iterrows():
        g = row.get('health_grade', '')
        r = row.get('risk_label', '')
        if g in grades and r in risks:
            matrix[grades.index(g)][risks.index(r)] += 1

    im = ax.imshow(matrix, cmap='YlOrRd', aspect='auto',
                   vmin=0, vmax=max(matrix.max(), 1))

    ax.set_xticks(range(len(risks)))
    ax.set_xticklabels(risks, fontsize=9, fontweight='bold')
    ax.set_yticks(range(len(grades)))
    ax.set_yticklabels([f'Grade {g}' for g in grades], fontsize=9, fontweight='bold')
    ax.set_xlabel('Risk Label', fontsize=9)
    ax.set_ylabel('Health Grade', fontsize=9)

    # Annotate cells
    for i in range(len(grades)):
        for j in range(len(risks)):
            val = int(matrix[i][j])
            if val > 0:
                ax.text(j, i, str(val), ha='center', va='center',
                        fontsize=12, fontweight='bold',
                        color='white' if matrix[i][j] > matrix.max() * 0.6 else 'black')

    plt.colorbar(im, ax=ax, shrink=0.8, label='Count')
    ax.set_title(f'{title_prefix}  Health Grade × Risk Label',
                 fontsize=11, fontweight='bold', loc='left')


# ── Figure C: Compliance Gap Frequency ───────────────────────────────────
def plot_compliance_gaps(df: pd.DataFrame, ax):
    """Horizontal bar chart of compliance gap frequencies."""
    gap_counter: Counter = Counter()
    total = len(df)

    for _, row in df.iterrows():
        gaps = row.get('compliance_gaps', [])
        if isinstance(gaps, list):
            for gap in gaps:
                if isinstance(gap, (list, tuple)) and len(gap) >= 2:
                    if gap[1] == 'unavailable':
                        gap_counter[gap[0]] += 1

    if not gap_counter:
        ax.text(0.5, 0.5, 'No compliance gaps found', ha='center', va='center',
                fontsize=12, transform=ax.transAxes)
        ax.axis('off')
        return

    # Sort by frequency
    sorted_gaps = gap_counter.most_common()
    labels = [g[0].replace('_', ' ') for g in sorted_gaps]
    counts = [g[1] for g in sorted_gaps]
    fracs = [c / total for c in counts]

    y_pos = np.arange(len(labels))
    bars = ax.barh(y_pos, fracs, color='#E53935', edgecolor='white',
                   linewidth=0.8, height=0.6)

    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=9, fontweight='bold')
    ax.set_xlabel('Prevalence (fraction of samples)', fontsize=9)
    ax.set_xlim(0, 1.15)

    for bar, frac, count in zip(bars, fracs, counts):
        ax.text(bar.get_width() + 0.02, bar.get_y() + bar.get_height() / 2,
                f'{frac:.0%} ({count}/{total})',
                ha='left', va='center', fontsize=9, fontweight='bold')

    ax.set_title('C  Compliance Gap Prevalence', fontsize=11,
                 fontweight='bold', loc='left')
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.invert_yaxis()


# ── Figure D: Source vs Target Audit Profile Comparison ──────────────────
def plot_source_target_comparison(df_src: pd.DataFrame, df_tgt: pd.DataFrame, ax):
    """Grouped bar comparing key audit metrics between source and target."""
    metrics = []

    def safe_rate(df, col, val):
        if df.empty:
            return 0
        return (df[col] == val).sum() / len(df)

    def safe_mean(df, col):
        if df.empty or col not in df.columns:
            return 0
        vals = pd.to_numeric(df[col], errors='coerce').dropna()
        return vals.mean() if len(vals) > 0 else 0

    labels = []
    src_vals = []
    tgt_vals = []

    # Admissibility pass rate
    labels.append('Admissibility\nPass Rate')
    src_vals.append(safe_rate(df_src, 'admissibility', 'pass'))
    tgt_vals.append(safe_rate(df_tgt, 'admissibility', 'pass'))

    # Grade A+B rate
    labels.append('Grade A+B\nRate')
    src_vals.append(
        (safe_rate(df_src, 'health_grade', 'A') + safe_rate(df_src, 'health_grade', 'B')))
    tgt_vals.append(
        (safe_rate(df_tgt, 'health_grade', 'A') + safe_rate(df_tgt, 'health_grade', 'B')))

    # Mean process credibility
    labels.append('Mean Process\nCredibility')
    src_vals.append(safe_mean(df_src, 'process_credibility'))
    tgt_vals.append(safe_mean(df_tgt, 'process_credibility'))

    # Mean capacity SOH
    labels.append('Mean\nCapacity SOH')
    src_vals.append(safe_mean(df_src, 'capacity_soh_f'))
    tgt_vals.append(safe_mean(df_tgt, 'capacity_soh_f'))

    x = np.arange(len(labels))
    width = 0.32

    bars1 = ax.bar(x - width / 2, src_vals, width, label='Lu (Source)',
                   color='#5B9BD5', edgecolor='white', linewidth=0.8)
    bars2 = ax.bar(x + width / 2, tgt_vals, width, label='NASA (Target)',
                   color='#1B5E20', edgecolor='white', linewidth=0.8)

    # Value labels
    for bars in [bars1, bars2]:
        for bar in bars:
            h = bar.get_height()
            if h > 0:
                ax.text(bar.get_x() + bar.get_width() / 2, h + 0.015,
                        f'{h:.2f}', ha='center', va='bottom', fontsize=8,
                        fontweight='bold')

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9, fontweight='bold')
    ax.set_ylim(0, 1.15)
    ax.set_ylabel('Value', fontsize=9)
    ax.legend(fontsize=9)
    ax.set_title('D  Source vs Target Audit Profile', fontsize=11,
                 fontweight='bold', loc='left')
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)


# ── Main ─────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-dir", type=Path,
        default=Path("results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare"))
    parser.add_argument("--nasa-dir", type=Path,
        default=Path("results/ablation_nasa_v4"))
    parser.add_argument("--out-dir", type=Path,
        default=Path("results/display_v4/figures"))
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    print("Loading source (Lu) Path B reports ...")
    df_src = load_source_reports(args.source_dir)
    print(f"  {len(df_src)} reports loaded")

    print("Loading target (NASA) audit results ...")
    df_tgt = load_nasa_reports(args.nasa_dir)
    print(f"  {len(df_tgt)} reports loaded")

    # Print summaries
    print("\n── Source (Lu) Summary ──")
    if not df_src.empty:
        print(f"  Routing Decision: {df_src['routing_decision'].value_counts().to_dict()}")
        print(f"  Health Grade: {df_src.get('health_grade', pd.Series()).value_counts().to_dict()}")
        print(f"  Risk Label: {df_src.get('risk_label', pd.Series()).value_counts().to_dict()}")

    print("\n── Target (NASA) Summary ──")
    if not df_tgt.empty:
        print(f"  Routing Decision: {df_tgt['routing_decision'].value_counts().to_dict()}")
        if 'health_grade' in df_tgt.columns:
            print(f"  Health Grade: {df_tgt['health_grade'].value_counts().to_dict()}")
        print(f"  Admissibility: {df_tgt['admissibility'].value_counts().to_dict()}")

    # ── Composite figure ─────────────────────────────────────────────
    fig, axes = plt.subplots(2, 2, figsize=(16, 12))

    print("\nPlotting ...")
    plot_routing_decision_dist(df_src, df_tgt, axes[0, 0])
    plot_grade_risk_heatmap(df_src, axes[0, 1])
    plot_compliance_gaps(df_src, axes[1, 0])
    plot_source_target_comparison(df_src, df_tgt, axes[1, 1])

    fig.suptitle('Structured Audit Result Analysis — Deployment Patterns',
                 fontsize=15, fontweight='bold', y=1.01)
    fig.tight_layout()
    fig.savefig(args.out_dir / 'fig6_audit_structured_analysis.png',
                dpi=200, bbox_inches='tight')
    plt.close(fig)
    print(f"\nSaved -> {args.out_dir / 'fig6_audit_structured_analysis.png'}")


if __name__ == "__main__":
    main()
