#!/usr/bin/env python3
"""Audit Knowledge Discovery Module — modelled after Li et al. (2026) Figure 4.

Reads three-arm audit reports and produces four panels mirroring the ESS paper:

  Panel A — Word cloud of audit report keywords (per arm)
  Panel B — Claim-type × evidence-field bipartite network
             (large nodes = claim types, small nodes = evidence fields,
              edges = co-occurrence, colour = arm)
  Panel C — Hierarchical clustering dendrogram of evidence-field usage profiles
  Panel D — t-SNE semantic embedding of individual reports, coloured by arm

Usage:
    python scripts/build_audit_keyword_analysis.py \\
        --results-dir results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare \\
        --out-dir results/display_v4/figures
"""
from __future__ import annotations

import argparse
import re
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import networkx as nx
import numpy as np
from scipy.cluster.hierarchy import linkage, dendrogram, fcluster
from scipy.spatial.distance import pdist
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.manifold import TSNE


# ── Arm metadata ─────────────────────────────────────────────────────────
ARM_META = {
    "rf_path_a":       {"label": "RF Path A",
                        "color": "#9E9E9E", "marker": "o"},
    "rf_saber_path_a": {"label": "SABER Path A",
                        "color": "#5B9BD5", "marker": "s"},
    "rf_saber_path_b": {"label": "SABER Path B",
                        "color": "#1B5E20", "marker": "D"},
}

# ── Evidence-field vocabulary ────────────────────────────────────────────
# These are the 33 evidence-package fields. We detect whether each report
# mentions / references them (by name or clear paraphrase).
EVIDENCE_FIELDS = {
    # SOH & Prediction
    "capacity_soh":          [r"capacity.soh", r"capacity.*0\.\d{3,}"],
    "energy_soh":            [r"energy.soh", r"energy.*0\.\d{3,}"],
    "health_grade":          [r"health.grade", r"grade\s*[a-d]"],
    "prediction_interval":   [r"prediction.interval", r"interval.*\[.*\]"],
    "risk_label":            [r"risk.label", r"risk.*(?:high|medium|low)"],
    # Uncertainty
    "aleatoric_uncertainty": [r"aleatoric"],
    "epistemic_uncertainty": [r"epistemic"],
    "prognosis_confidence":  [r"prognosis.*confidence", r"prognosis.*(?:high|medium|low)"],
    "present_state_confidence": [r"present.state.*confidence"],
    # Attribution
    "dominant_attributed_feature": [r"dominant.*(?:feature|driver)", r"sensitivity.effect"],
    "physical_attribution":  [r"physical.attribution", r"degradation.mechanism"],
    "algorithm_family":      [r"algorithm.family", r"random.forest", r"model.*(?:svr|lstm|gpr)"],
    # Domain shift
    "domain_shift":          [r"domain.shift", r"mmd", r"distribution.*shift"],
    # Operational
    "protocol_binding":      [r"protocol.binding", r"in.protocol"],
    "quality_flags":         [r"quality.flag", r"short.charge.segment"],
    "input_segment_metadata":[r"segment.metadata", r"voltage.window", r"temperature.band"],
    "mechanism_model_outputs":[r"mechanism.model", r"internal.resistance", r"fade.rate"],
    # Compliance
    "compliance_gaps":       [r"compliance.gap", r"gap_\d+"],
    "policy_context":        [r"policy.context", r"(?:act|law)\s+\d{4}", r"policy.*provision"],
    "metadata_availability": [r"metadata.*(?:avail|unavail)", r"bms.*version", r"balancing.state"],
    # Retrieval
    "retrieval_context":     [r"retrieval.context", r"same.vehicle.*hit", r"semantic.retrieval"],
    # Credibility
    "process_credibility":   [r"process.credibility", r"credibility.*(?:score|level)"],
    "audit_admissibility":   [r"audit.*admissibility", r"admissibility.*(?:pass|block)"],
    # Other
    "future_band":           [r"future.band", r"projected.*soh"],
    "soh_change_event":      [r"soh.change", r"soh.delta", r"previous.soh"],
    "triggered_thresholds":  [r"triggered.threshold"],
    "predictor_collapse_flag":[r"predictor.collapse"],
    "predictor_head_agreement":[r"head.agreement"],
    "credibility_features":  [r"credibility.feature"],
    "schema_version":        [r"schema.version", r"batteryclaw.evidence"],
}

# ── Claim-type categories (the "fault types" in our analogy) ─────────────
CLAIM_TYPES = {
    "Direct\nObservation":     [r"direct.observation", r"observed.*(?:peak|temperature|voltage|resistance)",
                                r"protocol.bound.*observation"],
    "Model\nInference":        [r"model.inference", r"sensitivity.effect", r"counterfactual",
                                r"dominant.*feature", r"projected.*soh", r"attribution"],
    "Policy\nConstraint":      [r"external.constraint", r"compliance.gap", r"policy.*provision",
                                r"(?:act|law)\s+\d{4}", r"warranty.*attribution", r"human.review"],
    "Inferential\nCaveat":     [r"inferential.caveat", r"unresolved.hypothesis",
                                r"cannot.be.(?:ruled|assessed)", r"advisory.*only"],
    "Retrieval\nSupported":    [r"retrieval.supported", r"same.vehicle.*hit",
                                r"historical.*support.*window"],
}


def load_arm_reports(results_dir: Path) -> dict[str, list[str]]:
    base = results_dir / "raw" / "source" / "audit_reports"
    corpus: dict[str, list[str]] = {}
    for arm in ARM_META:
        arm_dir = base / arm
        if not arm_dir.is_dir():
            raise FileNotFoundError(f"Missing: {arm_dir}")
        docs = []
        for fp in sorted(arm_dir.glob("*.md")):
            docs.append(fp.read_text(encoding="utf-8").lower())
        corpus[arm] = docs
        print(f"  {arm}: {len(docs)} reports")
    return corpus


def detect_fields(doc: str, field_patterns: dict[str, list[str]]) -> dict[str, int]:
    """Return {field: count_of_matches} for one document."""
    result = {}
    for field, pats in field_patterns.items():
        count = sum(len(re.findall(p, doc)) for p in pats)
        result[field] = count
    return result


def detect_presence(doc: str, field_patterns: dict[str, list[str]]) -> dict[str, bool]:
    """Return {field: True/False} for one document."""
    return {f: any(re.search(p, doc) for p in pats)
            for f, pats in field_patterns.items()}


# ── Panel A: Word cloud (per-arm, filtered to domain terms) ─────────────
def plot_panel_a(corpus: dict[str, list[str]], ax_list: list):
    """Three small word clouds — one per arm."""
    from wordcloud import WordCloud

    # Domain-relevant terms only: evidence field names + claim type terms
    domain_vocab = set()
    for pats in EVIDENCE_FIELDS.values():
        for p in pats:
            # extract readable words from regex
            words = re.findall(r"[a-z]{3,}", p)
            domain_vocab.update(words)
    for pats in CLAIM_TYPES.values():
        for p in pats:
            words = re.findall(r"[a-z]{3,}", p)
            domain_vocab.update(words)

    colormaps = {"rf_path_a": "Greys", "rf_saber_path_a": "Blues",
                 "rf_saber_path_b": "Greens"}

    for ax, (arm, docs) in zip(ax_list, corpus.items()):
        # Count domain term occurrences
        freqs: Counter = Counter()
        for doc in docs:
            tokens = re.findall(r"[a-z_]{3,}", doc)
            for t in tokens:
                if t in domain_vocab:
                    freqs[t] += 1
        if not freqs:
            freqs["(empty)"] = 1
        wc = WordCloud(width=600, height=400, background_color="white",
                       colormap=colormaps[arm], max_words=40,
                       prefer_horizontal=0.7
                       ).generate_from_frequencies(freqs)
        ax.imshow(wc, interpolation="bilinear")
        ax.set_title(ARM_META[arm]["label"], fontsize=10, fontweight="bold")
        ax.axis("off")


# ── Panel B: Bipartite network (claim-type ↔ evidence-field) ────────────
def plot_panel_b(corpus: dict[str, list[str]], ax):
    """Bipartite graph: large nodes = claim types, small nodes = evidence fields,
    edges = co-occurrence within same report, coloured by arm."""
    G = nx.Graph()

    # Add claim-type nodes (large)
    for ct in CLAIM_TYPES:
        G.add_node(ct, bipartite=0, node_type="claim")
    # Add evidence-field nodes (small)
    for ef in EVIDENCE_FIELDS:
        G.add_node(ef, bipartite=1, node_type="field")

    # Build edges per arm
    edge_arm_weights: dict[tuple, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for arm, docs in corpus.items():
        for doc in docs:
            ct_present = {ct for ct, pats in CLAIM_TYPES.items()
                          if any(re.search(p, doc) for p in pats)}
            ef_present = {ef for ef, pats in EVIDENCE_FIELDS.items()
                          if any(re.search(p, doc) for p in pats)}
            for ct in ct_present:
                for ef in ef_present:
                    edge_arm_weights[(ct, ef)][arm] += 1

    # Add edges with dominant arm colour
    arm_colors = {a: m["color"] for a, m in ARM_META.items()}
    for (ct, ef), arm_w in edge_arm_weights.items():
        total = sum(arm_w.values())
        dominant_arm = max(arm_w, key=arm_w.get)
        G.add_edge(ct, ef, weight=total, color=arm_colors[dominant_arm],
                    dominant_arm=dominant_arm)

    # Remove isolated field nodes
    isolated = [n for n in G.nodes if G.degree(n) == 0
                and G.nodes[n].get("node_type") == "field"]
    G.remove_nodes_from(isolated)

    if len(G.edges) == 0:
        ax.text(0.5, 0.5, "No edges (need more data)", ha="center", va="center")
        ax.axis("off")
        return

    # Layout: claim types on left, fields on right (bipartite layout)
    claim_nodes = [n for n in G.nodes if G.nodes[n].get("node_type") == "claim"]
    field_nodes = [n for n in G.nodes if G.nodes[n].get("node_type") == "field"]

    pos = {}
    for i, n in enumerate(claim_nodes):
        pos[n] = (-1, -i * 1.2)
    for i, n in enumerate(field_nodes):
        pos[n] = (1, -i * 0.45)

    # Draw edges
    edge_colors = [G[u][v]["color"] for u, v in G.edges]
    edge_widths = [0.3 + G[u][v]["weight"] * 0.15 for u, v in G.edges]
    nx.draw_networkx_edges(G, pos, ax=ax, edge_color=edge_colors,
                           width=edge_widths, alpha=0.35)

    # Draw claim-type nodes (large, red)
    nx.draw_networkx_nodes(G, pos, nodelist=claim_nodes, ax=ax,
                           node_color="#E53935", node_size=500,
                           edgecolors="white", linewidths=1.5)
    # Draw field nodes (small, coloured by which arm uses them most)
    field_colors = []
    for n in field_nodes:
        edges = G.edges(n, data=True)
        arm_score: dict[str, int] = defaultdict(int)
        for _, _, d in edges:
            arm_score[d["dominant_arm"]] += d["weight"]
        if arm_score:
            best = max(arm_score, key=arm_score.get)
            field_colors.append(arm_colors[best])
        else:
            field_colors.append("#BDBDBD")
    nx.draw_networkx_nodes(G, pos, nodelist=field_nodes, ax=ax,
                           node_color=field_colors, node_size=120,
                           edgecolors="white", linewidths=0.5)

    # Labels
    claim_labels = {n: n.replace("\n", " ") for n in claim_nodes}
    field_labels = {n: n.replace("_", " ")[:20] for n in field_nodes}
    nx.draw_networkx_labels(G, pos, labels=claim_labels, ax=ax,
                            font_size=7, font_weight="bold",
                            horizontalalignment="right")
    nx.draw_networkx_labels(G, pos, labels=field_labels, ax=ax,
                            font_size=5.5, horizontalalignment="left")

    # Legend
    handles = [mpatches.Patch(color="#E53935", label="Claim Type")]
    for a, m in ARM_META.items():
        handles.append(mpatches.Patch(color=m["color"], label=m["label"]))
    ax.legend(handles=handles, loc="lower right", fontsize=6, framealpha=0.9)
    ax.set_title("B  Claim-Type × Evidence-Field Network", fontsize=10,
                 fontweight="bold", loc="left")
    ax.axis("off")


# ── Panel C: Hierarchical clustering of evidence-field usage ─────────────
def plot_panel_c(corpus: dict[str, list[str]], ax):
    """Dendrogram clustering reports by evidence-field usage profile."""
    all_docs = []
    all_labels = []
    all_colors = []
    for arm, docs in corpus.items():
        for i, doc in enumerate(docs):
            all_docs.append(doc)
            all_labels.append(f"{ARM_META[arm]['label']}_{i+1}")
            all_colors.append(ARM_META[arm]["color"])

    fields = list(EVIDENCE_FIELDS.keys())
    # Build binary matrix: (n_docs, n_fields)
    matrix = np.zeros((len(all_docs), len(fields)))
    for i, doc in enumerate(all_docs):
        presence = detect_presence(doc, EVIDENCE_FIELDS)
        for j, f in enumerate(fields):
            matrix[i, j] = 1.0 if presence[f] else 0.0

    # Hierarchical clustering
    if matrix.shape[0] < 2:
        ax.text(0.5, 0.5, "Need >= 2 reports", ha="center", va="center")
        ax.axis("off")
        return

    dist = pdist(matrix, metric="jaccard")
    # Replace NaN with 1.0 (max distance) for identical zero-vectors
    dist = np.nan_to_num(dist, nan=1.0)
    Z = linkage(dist, method="ward")

    # Custom leaf colours by arm
    arm_color_map = {}
    for arm, meta in ARM_META.items():
        arm_color_map[meta["label"]] = meta["color"]

    def leaf_color_func(idx):
        label = all_labels[idx]
        for prefix, color in arm_color_map.items():
            if label.startswith(prefix):
                return color
        return "#000000"

    dend = dendrogram(Z, labels=all_labels, ax=ax, orientation="left",
                      leaf_font_size=6, no_labels=False,
                      color_threshold=0.7 * max(Z[:, 2]))

    # Colour the leaf labels
    ylbls = ax.get_ymajorticklabels()
    for lbl in ylbls:
        txt = lbl.get_text()
        for prefix, color in arm_color_map.items():
            if txt.startswith(prefix):
                lbl.set_color(color)
                lbl.set_fontweight("bold")
                break

    ax.set_title("C  Evidence-Field Usage Clustering", fontsize=10,
                 fontweight="bold", loc="left")
    ax.set_xlabel("Distance", fontsize=8)


# ── Panel D: t-SNE semantic embedding ────────────────────────────────────
def plot_panel_d(corpus: dict[str, list[str]], ax):
    """t-SNE of TF-IDF vectors, coloured by arm."""
    all_docs = []
    all_arms = []
    for arm, docs in corpus.items():
        for doc in docs:
            all_docs.append(doc)
            all_arms.append(arm)

    vec = TfidfVectorizer(max_features=500, stop_words="english",
                          token_pattern=r"\b[a-z]{3,}\b")
    X = vec.fit_transform(all_docs).toarray()

    n = X.shape[0]
    perplexity = min(5, n - 1) if n > 2 else 1
    tsne = TSNE(n_components=2, perplexity=perplexity, random_state=42,
                max_iter=1000, learning_rate="auto", init="pca")
    emb = tsne.fit_transform(X)

    for arm, meta in ARM_META.items():
        mask = [i for i, a in enumerate(all_arms) if a == arm]
        ax.scatter(emb[mask, 0], emb[mask, 1],
                   c=meta["color"], label=meta["label"],
                   marker=meta["marker"], s=80, alpha=0.85,
                   edgecolors="white", linewidths=0.8)

    ax.legend(fontsize=8, loc="best")
    ax.set_title("D  Semantic Similarity Clustering (t-SNE)", fontsize=10,
                 fontweight="bold", loc="left")
    ax.set_xlabel("t-SNE Component 1", fontsize=8)
    ax.set_ylabel("t-SNE Component 2", fontsize=8)
    ax.grid(alpha=0.3)


# ── Composite Figure ─────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Audit knowledge discovery")
    parser.add_argument("--results-dir", type=Path,
        default=Path("results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare"))
    parser.add_argument("--out-dir", type=Path,
        default=Path("results/display_v4/figures"))
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    print("Loading audit reports ...")
    corpus = load_arm_reports(args.results_dir)

    # ── 4-panel composite figure (mirroring Li et al. Figure 4) ──────
    fig = plt.figure(figsize=(18, 14))
    gs = fig.add_gridspec(2, 3, hspace=0.3, wspace=0.35,
                          width_ratios=[1, 1, 1])

    # Panel A: three word clouds across top row
    ax_a1 = fig.add_subplot(gs[0, 0])
    ax_a2 = fig.add_subplot(gs[0, 1])
    ax_a3 = fig.add_subplot(gs[0, 2])
    print("Panel A: word clouds ...")
    plot_panel_a(corpus, [ax_a1, ax_a2, ax_a3])
    ax_a1.set_title("A  " + ARM_META["rf_path_a"]["label"], fontsize=10,
                    fontweight="bold", loc="left")
    ax_a2.set_title("A  " + ARM_META["rf_saber_path_a"]["label"], fontsize=10,
                    fontweight="bold", loc="left")
    ax_a3.set_title("A  " + ARM_META["rf_saber_path_b"]["label"], fontsize=10,
                    fontweight="bold", loc="left")

    # Panel B: bipartite network (bottom left)
    ax_b = fig.add_subplot(gs[1, 0])
    print("Panel B: bipartite network ...")
    plot_panel_b(corpus, ax_b)

    # Panel C: dendrogram (bottom center)
    ax_c = fig.add_subplot(gs[1, 1])
    print("Panel C: hierarchical clustering ...")
    plot_panel_c(corpus, ax_c)

    # Panel D: t-SNE (bottom right)
    ax_d = fig.add_subplot(gs[1, 2])
    print("Panel D: t-SNE ...")
    plot_panel_d(corpus, ax_d)

    fig.suptitle("Audit Report Knowledge Discovery",
                 fontsize=16, fontweight="bold", y=0.98)
    fig.savefig(args.out_dir / "fig6_audit_knowledge_discovery.png",
                dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"\nSaved -> {args.out_dir / 'fig6_audit_knowledge_discovery.png'}")

    # ── Also save individual panels at higher res ────────────────────
    # Panel B standalone
    fig_b, ax_bs = plt.subplots(figsize=(10, 12))
    plot_panel_b(corpus, ax_bs)
    fig_b.savefig(args.out_dir / "fig7_audit_claim_evidence_network.png",
                  dpi=200, bbox_inches="tight")
    plt.close(fig_b)
    print(f"Saved -> {args.out_dir / 'fig7_audit_claim_evidence_network.png'}")

    print("\nDone.")


if __name__ == "__main__":
    main()
