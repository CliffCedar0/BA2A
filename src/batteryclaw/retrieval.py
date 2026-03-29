"""Audit Retrieval Layer using pplx-embed-context-v1-0.6b.

Provides contextual embedding retrieval for the audit pipeline:
- Ranks historical evidence windows by semantic relevance
- Retrieves criterion-support snippets
- Supports cross-vehicle reference retrieval
- Graceful degradation when model unavailable

The retrieval layer sits between evidence assembly and report writing.
It does NOT generate conclusions — only returns ranked support context.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


def _normalize_vehicle_id(vid: str) -> str:
    """Normalize a vehicle ID by stripping common prefixes for canonical comparison.

    E.g. 'car_42' -> '42', 'CAR_42' -> '42', '42' -> '42'.
    """
    s = str(vid).strip()
    # Strip car_ prefix (case-insensitive)
    if s.lower().startswith("car_"):
        s = s[4:]
    return s

# ── Global model cache (lazy load) ──
_embed_model = None
_embed_model_name = "perplexity-ai/pplx-embed-context-v1-0.6b"
_embed_dim = 1024


def _load_embed_model():
    """Lazy-load the embedding model. Returns None on failure."""
    global _embed_model
    if _embed_model is not None:
        return _embed_model
    try:
        from sentence_transformers import SentenceTransformer
        logger.info(f"Loading embedding model: {_embed_model_name}")
        _embed_model = SentenceTransformer(
            _embed_model_name,
            trust_remote_code=True,
            model_kwargs={"trust_remote_code": True},
            tokenizer_kwargs={"trust_remote_code": True},
        )
        logger.info("Embedding model loaded successfully")
        return _embed_model
    except Exception as e:
        logger.warning(f"Failed to load embedding model: {e}")
        return None


def _encode(texts: list[str]) -> np.ndarray | None:
    """Encode texts to embeddings. Returns None on failure."""
    model = _load_embed_model()
    if model is None:
        return None
    try:
        return model.encode(texts, normalize_embeddings=True)
    except Exception as e:
        logger.warning(f"Embedding encode failed: {e}")
        return None


def cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity between two normalized vectors."""
    return float(np.dot(a, b))


# ── Evidence Index ──

@dataclass
class EvidenceItem:
    """One retrievable evidence item in the index."""
    item_id: str
    item_type: str  # historical_window | criterion_support | cross_vehicle_reference | external_reference_case
    vehicle_id: str
    segment_id: str
    time_range: str
    text: str  # natural language summary for embedding
    metadata: dict = field(default_factory=dict)
    embedding: np.ndarray | None = None


class EvidenceIndex:
    """In-memory evidence index for retrieval."""

    def __init__(self):
        self.items: list[EvidenceItem] = []
        self._embeddings: np.ndarray | None = None

    def add(self, item: EvidenceItem):
        self.items.append(item)
        self._embeddings = None  # invalidate cache

    def build(self):
        """Compute embeddings for all items."""
        if not self.items:
            return
        texts = [item.text for item in self.items]
        embs = _encode(texts)
        if embs is not None:
            self._embeddings = embs
            for item, emb in zip(self.items, embs):
                item.embedding = emb

    def query(self, query_text: str, top_k: int = 5,
              vehicle_filter: str | None = None,
              type_filter: str | None = None) -> list[tuple[EvidenceItem, float]]:
        """Retrieve top-k items by semantic similarity.

        Returns list of (item, similarity_score) tuples.
        """
        if self._embeddings is None or len(self.items) == 0:
            return []

        q_emb = _encode([query_text])
        if q_emb is None:
            return []

        scores = self._embeddings @ q_emb[0]

        # Apply filters
        mask = np.ones(len(self.items), dtype=bool)
        if vehicle_filter:
            norm_filter = _normalize_vehicle_id(vehicle_filter)
            mask &= np.array([_normalize_vehicle_id(it.vehicle_id) == norm_filter for it in self.items])
        if type_filter:
            mask &= np.array([it.item_type == type_filter for it in self.items])

        filtered_idx = np.where(mask)[0]
        if len(filtered_idx) == 0:
            return []

        filtered_scores = scores[filtered_idx]
        top_idx = filtered_idx[np.argsort(-filtered_scores)[:top_k]]

        return [(self.items[i], float(scores[i])) for i in top_idx]


# ── Retrieval Context Builder ──

def build_evidence_index(records: list[dict], vehicle_id_field: str = "car") -> EvidenceIndex:
    """Build an evidence index from training/historical records.

    Each record should have:
    - vehicle_id (or 'car')
    - features or summary text
    - segment metadata
    """
    index = EvidenceIndex()

    for i, rec in enumerate(records):
        vid = str(rec.get(vehicle_id_field, rec.get("car", f"unknown_{i}")))
        soh = rec.get("soh", rec.get("soh_proxy", 0))
        mileage = rec.get("mileage", 0)
        imbalance = rec.get("imbalance", 0)

        # Build natural language summary for embedding
        text = (
            f"Vehicle {vid} charging segment: "
            f"SOH={soh:.3f}, mileage={mileage:.0f}km, "
            f"cell imbalance={imbalance:.4f}V"
        )

        if rec.get("temp_mean"):
            text += f", temperature={rec['temp_mean']:.1f}C"

        item = EvidenceItem(
            item_id=f"hist_{vid}_{i}",
            item_type="historical_window",
            vehicle_id=vid,
            segment_id=str(i),
            time_range="",
            text=text,
            metadata={"soh": soh, "mileage": mileage, "imbalance": imbalance},
        )
        index.add(item)

    logger.info(f"Building evidence index with {len(index.items)} items...")
    index.build()
    return index


def build_retrieval_context(
    evidence_package: dict,
    evidence_index: EvidenceIndex,
    vehicle_id: str,
    top_k: int = 5,
) -> dict:
    """Build retrieval_context artifact for one audit target.

    Returns a structured dict consumed by criterion cards and report generation.
    """
    t0 = time.time()

    # Build query from current evidence
    cap_soh = evidence_package.get("capacity_soh", 0)
    query_text = (
        f"Battery health audit for vehicle {vehicle_id}: "
        f"capacity SOH={cap_soh:.3f}"
    )

    proto = evidence_package.get("protocol_binding", {})
    if proto:
        query_text += f", protocol={proto.get('protocol_id', 'unknown')}"

    mech = evidence_package.get("mechanism_model_outputs", {})
    if mech:
        r_int = mech.get("internal_resistance_mohm", "N/A")
        fade = mech.get("capacity_fade_rate_pct_per_10kkm", "N/A")
        query_text += f", R_int={r_int}mΩ, fade_rate={fade}%/10kkm"

    # ── Same-vehicle retrieval ──
    same_vehicle_hits = evidence_index.query(
        query_text, top_k=top_k, vehicle_filter=vehicle_id
    )

    # ── Cross-vehicle retrieval ──
    cross_vehicle_hits = evidence_index.query(
        query_text, top_k=top_k, vehicle_filter=None
    )
    # Remove same-vehicle hits from cross results
    same_ids = {h[0].item_id for h in same_vehicle_hits}
    cross_vehicle_hits = [(it, sc) for it, sc in cross_vehicle_hits if it.item_id not in same_ids]

    # ── Build retrieval_context artifact ──
    def _item_to_dict(item: EvidenceItem, score: float) -> dict:
        return {
            "item_id": item.item_id,
            "item_type": item.item_type,
            "vehicle_id": item.vehicle_id,
            "segment_id": item.segment_id,
            "time_range": item.time_range,
            "similarity_score": round(score, 4),
            "support_role": "same_vehicle" if _normalize_vehicle_id(item.vehicle_id) == _normalize_vehicle_id(vehicle_id) else "cross_vehicle",
            "support_text": item.text,
            "source_scope": "training_history",
        }

    retrieved_items = (
        [_item_to_dict(it, sc) for it, sc in same_vehicle_hits]
        + [_item_to_dict(it, sc) for it, sc in cross_vehicle_hits[:top_k]]
    )

    # Top support window
    top_support = retrieved_items[0] if retrieved_items else None

    # Retrieval confidence
    if same_vehicle_hits and same_vehicle_hits[0][1] > 0.8:
        retrieval_confidence = "HIGH"
    elif same_vehicle_hits and same_vehicle_hits[0][1] > 0.6:
        retrieval_confidence = "MEDIUM"
    elif cross_vehicle_hits and cross_vehicle_hits[0][1] > 0.6:
        retrieval_confidence = "MEDIUM"
    else:
        retrieval_confidence = "LOW"

    # Failures
    failures = []
    if not same_vehicle_hits:
        failures.append("no_same_vehicle_matches")
    if not cross_vehicle_hits:
        failures.append("no_cross_vehicle_matches")
    if evidence_index._embeddings is None:
        failures.append("embedding_index_unavailable")

    retrieval_context = {
        "query_id": f"audit_{vehicle_id}",
        "query_text": query_text,
        "embed_model": _embed_model_name,
        "embed_model_version": "v1-0.6b",
        "retrieved_items": retrieved_items,
        "same_vehicle_hits": len(same_vehicle_hits),
        "cross_vehicle_hits": len(cross_vehicle_hits),
        "top_support_window": top_support,
        "retrieval_notes": f"Retrieved {len(retrieved_items)} items in {time.time()-t0:.2f}s",
        "retrieval_confidence": retrieval_confidence,
        "retrieval_failures": failures,
        "retrieval_enabled": True,
    }

    return retrieval_context


def run_retrieval_support_skill(evidence_package: dict, vehicle_id: str, retrieval_index, top_k: int = 5) -> dict:
    """Internal retrieval skill for the Audit Agent.

    Wraps existing retrieval logic so the Audit Agent can invoke retrieval
    as an internal skill rather than requiring external injection.

    Returns a retrieval_context dict ready to merge into an evidence_package.
    """
    if retrieval_index is None:
        return build_retrieval_context_fallback(vehicle_id, reason="retrieval_index_not_provided")

    try:
        return build_retrieval_context(evidence_package, retrieval_index, vehicle_id, top_k=top_k)
    except Exception as e:
        logger.warning("Retrieval support skill failed for %s: %s", vehicle_id, e)
        return build_retrieval_context_fallback(vehicle_id, reason=str(e))


def build_retrieval_context_fallback(vehicle_id: str, reason: str = "embedding_model_unavailable") -> dict:
    """Return a fallback retrieval_context when retrieval is unavailable."""
    return {
        "query_id": f"audit_{vehicle_id}",
        "query_text": "",
        "embed_model": _embed_model_name,
        "embed_model_version": "v1-0.6b",
        "retrieved_items": [],
        "same_vehicle_hits": 0,
        "cross_vehicle_hits": 0,
        "top_support_window": None,
        "retrieval_notes": f"Retrieval unavailable: {reason}",
        "retrieval_confidence": "unavailable",
        "retrieval_failures": [reason],
        "retrieval_enabled": False,
    }


# ── Hybrid Re-Ranking ──

def hybrid_rerank(
    candidates: list[tuple[EvidenceItem, float]],
    counterfactual_scores: dict[str, float] | None = None,
    protocol_compatibility: dict[str, float] | None = None,
    data_quality: dict[str, float] | None = None,
    weights: dict[str, float] | None = None,
) -> list[tuple[EvidenceItem, float]]:
    """Re-rank evidence candidates using hybrid policy.

    Combines:
    - retrieval_score (semantic similarity)
    - counterfactual_sensitivity_score
    - protocol_compatibility_score
    - data_quality_score
    """
    if not candidates:
        return []

    w = weights or {
        "retrieval": 0.4,
        "counterfactual": 0.3,
        "protocol": 0.2,
        "quality": 0.1,
    }

    scored = []
    for item, sim_score in candidates:
        iid = item.item_id
        cs = counterfactual_scores.get(iid, 0.5) if counterfactual_scores else 0.5
        pc = protocol_compatibility.get(iid, 0.5) if protocol_compatibility else 0.5
        dq = data_quality.get(iid, 0.5) if data_quality else 0.5

        combined = (
            w["retrieval"] * sim_score
            + w["counterfactual"] * cs
            + w["protocol"] * pc
            + w["quality"] * dq
        )
        scored.append((item, combined))

    scored.sort(key=lambda x: -x[1])
    return scored
