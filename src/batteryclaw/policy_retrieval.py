"""Policy-Aware Audit Retrieval using pplx-embed-context-v1-0.6b.

Retrieves relevant laws, regulations, standards, and guidance for
battery health audit reports. Australia-first in v1.

This module:
- Indexes policy documents as ordered chunk lists (contextual embeddings)
- Routes queries to relevant policy domains
- Builds policy_context and compliance_gaps artifacts
- Never generates legal conclusions — only retrieves support evidence

Architecture:
  evidence_package → policy_router → policy_query_builder →
  policy_retriever → policy_context + compliance_gaps →
  criterion_cards (extended) → deterministic report
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

# ── Embedding models ──
_context_model = None  # for document chunks
_query_model = None    # for queries
_CONTEXT_MODEL_NAME = "perplexity-ai/pplx-embed-context-v1-0.6b"
_QUERY_MODEL_NAME = "perplexity-ai/pplx-embed-context-v1-0.6b"  # fallback: same model


def _policy_accessed_fallback() -> str:
    return dt.date.today().isoformat()


def render_authority_level(document_type: str | None, authority_level: Any = None) -> str:
    """Render policy authority as a reader-facing legal label."""
    doc = str(document_type or "").strip().lower()
    if doc == "statute":
        return "statute"
    if doc == "regulation":
        return "regulation"
    if doc in {"standard", "regulator_guidance", "government_program_rule"}:
        return "guidance"
    if isinstance(authority_level, str):
        norm = authority_level.strip().lower().replace("_", " ")
        if norm in {"statute", "regulation"}:
            return norm
        if norm in {"guidance", "standard", "regulator guidance", "government program rule"}:
            return "guidance"
        if norm == "advisory corpus":
            return "advisory corpus"
        if norm.isdigit():
            authority_level = int(norm)
    if isinstance(authority_level, (int, float)):
        level = int(authority_level)
        if level <= 1:
            return "regulation" if doc == "regulation" else "statute"
        if level <= 4:
            return "guidance"
        return "advisory corpus"
    return "advisory corpus"


def _load_context_model():
    global _context_model
    if _context_model is not None:
        return _context_model
    try:
        from sentence_transformers import SentenceTransformer
        _context_model = SentenceTransformer(
            _CONTEXT_MODEL_NAME,
            trust_remote_code=True,
            model_kwargs={"trust_remote_code": True},
            tokenizer_kwargs={"trust_remote_code": True},
        )
        return _context_model
    except Exception as e:
        logger.warning(f"Policy context model unavailable: {e}")
        return None


def _encode_chunks(texts: list[str]) -> np.ndarray | None:
    model = _load_context_model()
    if model is None:
        return None
    try:
        return model.encode(texts, normalize_embeddings=True)
    except Exception as e:
        logger.warning(f"Chunk encoding failed: {e}")
        return None


def _encode_query(text: str) -> np.ndarray | None:
    # Single-model fallback: use context model for queries too
    model = _load_context_model()
    if model is None:
        return None
    try:
        return model.encode([text], normalize_embeddings=True)[0]
    except Exception as e:
        logger.warning(f"Query encoding failed: {e}")
        return None


# ── Policy Corpus ──

DOCUMENT_TYPES = [
    "statute", "regulation", "standard", "regulator_guidance",
    "government_program_rule", "industry_scheme_rule",
    "product_safety_notice", "recall_notice",
]

AUTHORITY_LEVELS = {
    "statute": 1, "regulation": 1,
    "standard": 2,
    "regulator_guidance": 3,
    "government_program_rule": 4,
    "industry_scheme_rule": 5,
    "informational_guidance": 6,
}

POLICY_DOMAINS = [
    "consumer_disclosure",
    "warranty_support",
    "battery_safety",
    "transport_and_storage",
    "installation_and_stationary_use",
    "recycling_and_end_of_life",
    "product_recall_and_product_safety",
]


@dataclass
class PolicyChunk:
    doc_id: str
    chunk_id: str
    title: str
    source_url: str
    jurisdiction: str
    issuing_body: str
    document_type: str
    authority_level: int
    effective_date: str
    version_or_revision: str
    section_citation: str
    section_heading: str
    chunk_text: str
    accessed_at: str = ""
    domain_tags: list[str] = field(default_factory=list)
    obligation_level: str = "informational"  # mandatory / recommended / informational
    human_review_required: bool = False
    embedding: np.ndarray | None = None


class PolicyCorpus:
    """Indexed corpus of policy documents for retrieval."""

    def __init__(self):
        self.chunks: list[PolicyChunk] = []
        self._embeddings: np.ndarray | None = None

    def add(self, chunk: PolicyChunk):
        self.chunks.append(chunk)
        self._embeddings = None

    def build_index(self):
        if not self.chunks:
            return
        texts = [c.chunk_text for c in self.chunks]
        embs = _encode_chunks(texts)
        if embs is not None:
            self._embeddings = embs
            for chunk, emb in zip(self.chunks, embs):
                chunk.embedding = emb
            logger.info(f"Policy corpus indexed: {len(self.chunks)} chunks")

    def retrieve(self, query_text: str, top_k: int = 5,
                 jurisdiction: str | None = None,
                 domain: str | None = None,
                 max_authority: int | None = None) -> list[tuple[PolicyChunk, float]]:
        if self._embeddings is None:
            return []

        q_emb = _encode_query(query_text)
        if q_emb is None:
            return []

        scores = self._embeddings @ q_emb

        # Metadata prefilter
        mask = np.ones(len(self.chunks), dtype=bool)
        if jurisdiction:
            mask &= np.array([c.jurisdiction.lower() == jurisdiction.lower()
                              or c.jurisdiction.lower() == "international"
                              for c in self.chunks])
        if domain:
            mask &= np.array([domain in c.domain_tags for c in self.chunks])
        if max_authority:
            mask &= np.array([c.authority_level <= max_authority for c in self.chunks])

        filtered_idx = np.where(mask)[0]
        if len(filtered_idx) == 0:
            return []

        filtered_scores = scores[filtered_idx]
        top_idx = filtered_idx[np.argsort(-filtered_scores)[:top_k]]

        results = [(self.chunks[i], float(scores[i])) for i in top_idx]

        # Authority-level reranking: boost higher authority
        results.sort(key=lambda x: (-0.7 * x[1] - 0.3 * (1.0 / max(x[0].authority_level, 1))))

        return results[:top_k]


# ── Local Corpus Loader ──

_CORPUS_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "policy_corpus"
_INDEX_PATH = _CORPUS_DIR / "index.json"
_EMBEDDINGS_PATH = _CORPUS_DIR / "embeddings.npy"
_MANIFEST_PATH = _CORPUS_DIR / "manifest.json"


def _read_manifest() -> dict | None:
    """Read the corpus manifest, returning None if unavailable."""
    if not _MANIFEST_PATH.exists():
        return None
    try:
        with open(_MANIFEST_PATH) as fh:
            return json.load(fh)
    except Exception as exc:
        logger.warning("Failed to read corpus manifest: %s", exc)
        return None


def load_local_corpus(corpus_dir: str | Path = "data/policy_corpus") -> PolicyCorpus | None:
    """Load the pre-built local policy corpus from *corpus_dir*.

    Parameters
    ----------
    corpus_dir : str or Path
        Path to the corpus directory.  Relative paths are resolved from the
        project root (two levels above this source file).  Defaults to
        ``data/policy_corpus``.

    Returns a populated PolicyCorpus with pre-computed embeddings (if
    available) or None if the local corpus does not exist.
    """
    corpus_path = Path(corpus_dir)
    if not corpus_path.is_absolute():
        corpus_path = Path(__file__).resolve().parent.parent.parent / corpus_path

    index_path = corpus_path / "index.json"
    embeddings_path = corpus_path / "embeddings.npy"

    if not index_path.exists():
        logger.info("Local policy corpus not found at %s", index_path)
        return None

    try:
        with open(index_path) as fh:
            chunk_dicts = json.load(fh)
    except Exception as exc:
        logger.warning("Failed to read local index: %s", exc)
        return None

    corpus = PolicyCorpus()
    for cd in chunk_dicts:
        corpus.add(PolicyChunk(
            doc_id=cd["doc_id"],
            chunk_id=cd["chunk_id"],
            title=cd["title"],
            source_url=cd["source_url"],
            jurisdiction=cd.get("jurisdiction", "Australia"),
            issuing_body=cd.get("issuing_body", ""),
            document_type=cd["document_type"],
            authority_level=cd.get("authority_level", AUTHORITY_LEVELS.get(cd["document_type"], 6)),
            effective_date=cd.get("effective_date", ""),
            version_or_revision=cd.get("version_or_revision", ""),
            section_citation=cd.get("section_citation", ""),
            section_heading=cd.get("section_heading", ""),
            chunk_text=cd["chunk_text"],
            accessed_at=cd.get("accessed_at", ""),
            domain_tags=cd.get("domain_tags", []),
            obligation_level=cd.get("obligation_level", "informational"),
            human_review_required=cd.get("human_review_required", False),
        ))

    # Load pre-computed embeddings if available
    if embeddings_path.exists():
        try:
            embs = np.load(str(embeddings_path))
            if embs.shape[0] == len(corpus.chunks):
                corpus._embeddings = embs
                for chunk, emb in zip(corpus.chunks, embs):
                    chunk.embedding = emb
                logger.info(
                    "Loaded local corpus: %d chunks with embeddings (dim=%d)",
                    len(corpus.chunks), embs.shape[1],
                )
            else:
                logger.warning(
                    "Embedding count mismatch (%d vs %d chunks); re-encoding.",
                    embs.shape[0], len(corpus.chunks),
                )
                corpus.build_index()
        except Exception as exc:
            logger.warning("Failed to load embeddings: %s; re-encoding.", exc)
            corpus.build_index()
    else:
        # Try to build embeddings on the fly
        corpus.build_index()

    return corpus


# ── Built-in Australian Policy Corpus (v1) ──

def build_australian_corpus() -> PolicyCorpus:
    """Build the default Australian policy corpus with key battery-relevant provisions."""
    corpus = PolicyCorpus()

    # Each entry is a simplified representation of key provisions
    _sources = [
        {
            "doc_id": "ACL_2010",
            "title": "Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)",
            "source_url": "https://www.legislation.gov.au/C2004A00109/2022-07-01/text",
            "jurisdiction": "Australia",
            "issuing_body": "Australian Parliament",
            "document_type": "statute",
            "effective_date": "2010-01-01",
            "version_or_revision": "2022-07-01",
            "sections": [
                ("s54", "Guarantee as to acceptable quality",
                 "Goods supplied to a consumer must be of acceptable quality. "
                 "Goods are of acceptable quality if they are fit for all the purposes for which goods of that kind are commonly supplied, "
                 "acceptable in appearance and finish, free from defects, safe, and durable. "
                 "A reasonable consumer would regard them as acceptable having regard to their nature and price.",
                 ["consumer_disclosure", "warranty_support"], "mandatory", True),
                ("s55", "Guarantee as to fitness for any disclosed purpose",
                 "If a consumer makes known to the supplier any particular purpose for which goods are being acquired, "
                 "there is a guarantee that the goods are reasonably fit for that purpose.",
                 ["consumer_disclosure", "warranty_support"], "mandatory", True),
                ("s56", "Guarantee relating to the supply of goods by description",
                 "If goods are supplied by description, there is a guarantee that the goods correspond with the description. "
                 "This includes battery health disclosures provided at point of sale.",
                 ["consumer_disclosure"], "mandatory", True),
                ("s259", "Action against suppliers of goods",
                 "If a guarantee is not complied with, the consumer may recover damages. "
                 "The supplier is liable for damages suffered by the consumer because of the failure to comply.",
                 ["warranty_support"], "mandatory", True),
            ],
        },
        {
            "doc_id": "ACCC_CARS",
            "title": "ACCC Guidance: New and second-hand cars",
            "source_url": "https://www.accc.gov.au/business/specific-products-and-activities/buying-hiring-and-repairing-cars",
            "jurisdiction": "Australia",
            "issuing_body": "Australian Competition and Consumer Commission",
            "document_type": "regulator_guidance",
            "effective_date": "2023-01-01",
            "version_or_revision": "2024",
            "sections": [
                ("guidance_1", "Second-hand car disclosures",
                 "Dealers must not make false or misleading representations about the quality, value, or history of a vehicle. "
                 "Battery health information, if provided, must be accurate and not misleading. "
                 "Failing to disclose known defects may constitute misleading conduct.",
                 ["consumer_disclosure"], "recommended", True),
                ("guidance_2", "Consumer guarantees for vehicles",
                 "Consumer guarantees apply to both new and second-hand vehicles purchased from a dealer. "
                 "The battery, as a component, must be of acceptable quality relative to the age, price, and condition of the vehicle.",
                 ["warranty_support"], "recommended", True),
            ],
        },
        {
            "doc_id": "RVSA_2018",
            "title": "Road Vehicle Standards Act 2018",
            "source_url": "https://www.legislation.gov.au/Series/C2021C00555",
            "jurisdiction": "Australia",
            "issuing_body": "Australian Parliament",
            "document_type": "statute",
            "effective_date": "2018-12-10",
            "version_or_revision": "2021",
            "sections": [
                ("s10", "National road vehicle standards",
                 "Road vehicles must comply with applicable national road vehicle standards. "
                 "For electric vehicles, this includes battery system safety and performance requirements.",
                 ["battery_safety"], "mandatory", False),
            ],
        },
        {
            "doc_id": "WHS_2011",
            "title": "Work Health and Safety Act 2011",
            "source_url": "https://www.legislation.gov.au/C2011A00137",
            "jurisdiction": "Australia",
            "issuing_body": "Australian Parliament",
            "document_type": "statute",
            "effective_date": "2011-01-01",
            "version_or_revision": "2024",
            "sections": [
                ("s19", "Primary duty of care",
                 "A person conducting a business or undertaking must ensure, so far as is reasonably practicable, "
                 "the health and safety of workers and others. This includes managing risks from lithium-ion battery storage, "
                 "charging, and handling in workplace settings.",
                 ["battery_safety", "transport_and_storage"], "mandatory", True),
            ],
        },
        {
            "doc_id": "ADG_CODE",
            "title": "Australian Dangerous Goods Code",
            "source_url": "https://www.ntc.gov.au/codes-and-guidelines/australian-dangerous-goods-code",
            "jurisdiction": "Australia",
            "issuing_body": "National Transport Commission",
            "document_type": "standard",
            "effective_date": "2022-01-01",
            "version_or_revision": "7.8",
            "sections": [
                ("class_9", "Lithium-ion battery classification",
                 "Lithium-ion batteries are classified as Class 9 miscellaneous dangerous goods. "
                 "Transport, packaging, and labeling requirements apply. "
                 "Damaged or defective batteries may require additional safety measures.",
                 ["transport_and_storage", "battery_safety"], "mandatory", False),
            ],
        },
        {
            "doc_id": "RWRA_2020",
            "title": "Recycling and Waste Reduction Act 2020",
            "source_url": "https://www.legislation.gov.au/C2020A00119/latest",
            "jurisdiction": "Australia",
            "issuing_body": "Australian Parliament",
            "document_type": "statute",
            "effective_date": "2020-12-16",
            "version_or_revision": "2024",
            "sections": [
                ("part_4", "Product stewardship",
                 "Products with significant environmental impact at end-of-life may be subject to product stewardship obligations. "
                 "This includes batteries. Manufacturers and importers may need to participate in approved stewardship schemes.",
                 ["recycling_and_end_of_life"], "mandatory", False),
            ],
        },
        {
            "doc_id": "BCYCLE",
            "title": "B-cycle Battery Stewardship Scheme",
            "source_url": "https://bcycle.com.au/",
            "jurisdiction": "Australia",
            "issuing_body": "Battery Stewardship Council",
            "document_type": "industry_scheme_rule",
            "effective_date": "2022-01-01",
            "version_or_revision": "2024",
            "sections": [
                ("scheme_1", "Battery collection and recycling obligations",
                 "B-cycle is Australia's national battery stewardship scheme. "
                 "Participating manufacturers and importers fund the collection and recycling of used batteries. "
                 "End-of-life batteries should be returned through approved collection points.",
                 ["recycling_and_end_of_life"], "recommended", False),
            ],
        },
        {
            "doc_id": "CHB_PROGRAM",
            "title": "Cheaper Home Batteries Program",
            "source_url": "https://www.dcceew.gov.au/energy/programs/cheaper-home-batteries/eligibility-information",
            "jurisdiction": "Australia",
            "issuing_body": "DCCEEW",
            "document_type": "government_program_rule",
            "effective_date": "2024-01-01",
            "version_or_revision": "2024",
            "sections": [
                ("eligibility_1", "Battery eligibility requirements",
                 "To be eligible for the Cheaper Home Batteries subsidy, batteries must be listed on the Clean Energy Council approved products list. "
                 "Batteries must meet relevant Australian Standards for safety and performance. "
                 "Installation must be performed by a CEC-accredited installer.",
                 ["installation_and_stationary_use"], "mandatory", False),
            ],
        },
        {
            "doc_id": "CEC_APPROVED",
            "title": "Clean Energy Council Approved Batteries",
            "source_url": "https://cleanenergycouncil.org.au/industry-programs/products-program/batteries",
            "jurisdiction": "Australia",
            "issuing_body": "Clean Energy Council",
            "document_type": "industry_scheme_rule",
            "effective_date": "2023-01-01",
            "version_or_revision": "2024",
            "sections": [
                ("approval_1", "Battery approval criteria",
                 "Batteries approved by the Clean Energy Council must demonstrate compliance with IEC 62619 or equivalent safety standards. "
                 "Performance testing and quality documentation are required for product listing. "
                 "SOH reporting is not currently a mandatory requirement for CEC listing but may become relevant for second-life applications.",
                 ["installation_and_stationary_use", "battery_safety"], "recommended", False),
            ],
        },
        {
            "doc_id": "ACCC_PRODUCT_SAFETY",
            "title": "ACCC Product Safety: Lithium-ion batteries",
            "source_url": "https://www.productsafety.gov.au/products/electronics-technology/batteries",
            "jurisdiction": "Australia",
            "issuing_body": "ACCC Product Safety",
            "document_type": "regulator_guidance",
            "effective_date": "2024-01-01",
            "version_or_revision": "2024",
            "sections": [
                ("safety_1", "Lithium-ion battery safety guidance",
                 "Lithium-ion batteries can pose fire and explosion risks if damaged, defective, or improperly used. "
                 "Suppliers must ensure batteries meet applicable safety standards. "
                 "Consumers should be warned about risks associated with damaged or degraded batteries.",
                 ["battery_safety", "product_recall_and_product_safety"], "recommended", True),
            ],
        },
    ]

    for src in _sources:
        for sec_cite, sec_head, sec_text, domains, obligation, human_review in src["sections"]:
            corpus.add(PolicyChunk(
                doc_id=src["doc_id"],
                chunk_id=f"{src['doc_id']}_{sec_cite}",
                title=src["title"],
                source_url=src["source_url"],
                jurisdiction=src["jurisdiction"],
                issuing_body=src["issuing_body"],
                document_type=src["document_type"],
                authority_level=AUTHORITY_LEVELS.get(src["document_type"], 6),
                effective_date=src["effective_date"],
                version_or_revision=src["version_or_revision"],
                section_citation=sec_cite,
                section_heading=sec_head,
                chunk_text=sec_text,
                domain_tags=domains,
                obligation_level=obligation,
                human_review_required=human_review,
            ))

    corpus.build_index()
    return corpus


# ── Policy Router ──

def route_policy_domains(evidence_package: dict) -> list[str]:
    """Determine which policy domains are relevant for this audit case."""
    domains = ["consumer_disclosure"]  # always relevant

    # Check for warranty-style language
    grade = evidence_package.get("health_grade", "")
    if grade in ("C", "D", "F"):
        domains.append("warranty_support")

    # Check for safety concerns
    flags = evidence_package.get("quality_flags", [])
    thresholds = evidence_package.get("triggered_thresholds", [])
    if flags or thresholds:
        domains.append("battery_safety")

    # Check for attribution being used
    daf = evidence_package.get("dominant_attributed_feature", {})
    if daf.get("feature_name"):
        domains.append("warranty_support")

    # Check metadata completeness
    meta = evidence_package.get("metadata_availability", {})
    if meta.get("bms_software_version") == "unavailable":
        domains.append("warranty_support")

    return list(set(domains))


# ── Policy Query Builder ──

def build_policy_queries(evidence_package: dict, domains: list[str],
                         jurisdiction: str = "Australia") -> list[dict]:
    """Build targeted policy queries from evidence gaps and decision targets."""
    queries = []

    cap_soh = evidence_package.get("capacity_soh", 0)
    meta = evidence_package.get("metadata_availability", {})
    missing_fields = [k for k, v in meta.items() if v == "unavailable"]

    for domain in domains:
        if domain == "consumer_disclosure":
            queries.append({
                "query_id": f"policy_{domain}",
                "query_text": (
                    f"{jurisdiction} consumer law battery health disclosure obligations. "
                    f"SOH={cap_soh:.3f}. Missing metadata: {', '.join(missing_fields) or 'none'}."
                ),
                "domain": domain,
                "jurisdiction": jurisdiction,
            })
        elif domain == "warranty_support":
            queries.append({
                "query_id": f"policy_{domain}",
                "query_text": (
                    f"{jurisdiction} warranty obligations for used EV battery. "
                    f"SOH={cap_soh:.3f}. Attribution available: {bool(evidence_package.get('dominant_attributed_feature', {}).get('feature_name'))}. "
                    f"Missing: {', '.join(missing_fields) or 'none'}."
                ),
                "domain": domain,
                "jurisdiction": jurisdiction,
            })
        elif domain == "battery_safety":
            queries.append({
                "query_id": f"policy_{domain}",
                "query_text": (
                    f"{jurisdiction} lithium-ion battery safety requirements for electric vehicle. "
                    f"Quality flags: {evidence_package.get('quality_flags', [])}."
                ),
                "domain": domain,
                "jurisdiction": jurisdiction,
            })

    return queries


# ── Policy Context Builder ──

def build_policy_context(
    evidence_package: dict,
    corpus: PolicyCorpus,
    jurisdiction: str = "Australia",
    top_k: int = 5,
    routing_mode: str = "jurisdiction_routed",
) -> dict:
    """Build policy_context artifact from evidence package and policy corpus."""
    if routing_mode not in {"jurisdiction_routed", "mixed_corpus_stress"}:
        raise ValueError(f"Unsupported routing_mode: {routing_mode}")

    t0 = time.time()

    domains = route_policy_domains(evidence_package)
    queries = build_policy_queries(evidence_package, domains, jurisdiction)

    all_hits = []
    failures = []

    accessed_values: list[str] = []

    for q in queries:
        hits = corpus.retrieve(
            q["query_text"], top_k=3,
            jurisdiction=jurisdiction if routing_mode == "jurisdiction_routed" else None,
            domain=q["domain"],
        )
        if not hits:
            failures.append(f"no_hits_for_{q['domain']}")
        for chunk, score in hits:
            chunk_accessed = chunk.accessed_at or _policy_accessed_fallback()
            if chunk_accessed:
                accessed_values.append(chunk_accessed)
            all_hits.append({
                "doc_id": chunk.doc_id,
                "chunk_id": chunk.chunk_id,
                "title": chunk.title,
                "source_url": chunk.source_url,
                "jurisdiction": chunk.jurisdiction,
                "section_citation": chunk.section_citation,
                "document_type": chunk.document_type,
                "authority_level": chunk.authority_level,
                "authority_label": render_authority_level(chunk.document_type, chunk.authority_level),
                "effective_date": chunk.effective_date,
                "version": chunk.version_or_revision,
                "version_or_revision": chunk.version_or_revision,
                "accessed_at": chunk_accessed,
                "similarity_score": round(score, 4),
                "support_text": chunk.chunk_text[:200] + "..." if len(chunk.chunk_text) > 200 else chunk.chunk_text,
                "support_role": q["domain"],
                "applies_directly": score > 0.7,
                "human_review_required": chunk.human_review_required,
                "obligation_level": chunk.obligation_level,
            })

    # Deduplicate by chunk_id
    seen = set()
    unique_hits = []
    for h in all_hits:
        if h["chunk_id"] not in seen:
            seen.add(h["chunk_id"])
            unique_hits.append(h)

    # Sort by authority then similarity
    unique_hits.sort(key=lambda h: (h["authority_level"], -h["similarity_score"]))

    top_hit = unique_hits[0] if unique_hits else None

    if corpus._embeddings is None:
        failures.append("embedding_index_unavailable")

    confidence = "HIGH" if top_hit and top_hit["similarity_score"] > 0.7 else \
                 "MEDIUM" if top_hit and top_hit["similarity_score"] > 0.5 else "LOW"

    # Read manifest for version / build-time metadata
    manifest = _read_manifest()
    accessed_at = accessed_values[0] if accessed_values else _policy_accessed_fallback()

    return {
        "query_id": f"policy_audit_{jurisdiction}",
        "queries": queries,
        "jurisdiction": jurisdiction,
        "policy_routing_mode": routing_mode,
        "retrieval_model_query": _QUERY_MODEL_NAME,
        "retrieval_model_document": _CONTEXT_MODEL_NAME,
        "policy_index_version": manifest["policy_index_version"] if manifest else "hardcoded-v1",
        "corpus_built_at": manifest["corpus_built_at"] if manifest else None,
        "retrieved_hits": unique_hits[:top_k],
        "top_policy_hit": top_hit,
        "accessed_at": accessed_at,
        "retrieval_confidence": confidence,
        "retrieval_failures": failures,
        "domains_queried": domains,
        "n_total_hits": len(unique_hits),
        "retrieval_time_s": round(time.time() - t0, 2),
    }


def run_policy_constraint_skill(
    evidence_package: dict,
    policy_corpus=None,
    jurisdiction: str = "Australia",
    top_k: int = 3,
    routing_mode: str = "jurisdiction_routed",
) -> tuple:
    """Internal policy skill for the Audit Agent.

    Wraps existing policy retrieval and compliance gap detection so the
    Audit Agent can invoke policy analysis as an internal skill rather
    than requiring external injection.

    Returns (policy_context, compliance_gaps).
    """
    if policy_corpus is None:
        return build_policy_context_fallback(jurisdiction, reason="policy_corpus_not_provided"), []

    try:
        pc = build_policy_context(
            evidence_package,
            policy_corpus,
            jurisdiction,
            top_k=top_k,
            routing_mode=routing_mode,
        )
        gaps = detect_compliance_gaps(evidence_package, pc)
        return pc, gaps
    except Exception as e:
        logger.warning("Policy constraint skill failed: %s", e)
        return build_policy_context_fallback(jurisdiction, reason=str(e), routing_mode=routing_mode), []


def build_policy_context_fallback(jurisdiction: str = "Australia",
                                   reason: str = "policy_corpus_unavailable",
                                   routing_mode: str = "jurisdiction_routed") -> dict:
    """Fallback when policy retrieval is unavailable."""
    return {
        "query_id": f"policy_audit_{jurisdiction}",
        "queries": [],
        "jurisdiction": jurisdiction,
        "policy_routing_mode": routing_mode,
        "retrieval_model_query": _QUERY_MODEL_NAME,
        "retrieval_model_document": _CONTEXT_MODEL_NAME,
        "policy_index_version": None,
        "corpus_built_at": None,
        "retrieved_hits": [],
        "top_policy_hit": None,
        "accessed_at": _policy_accessed_fallback(),
        "retrieval_confidence": "unavailable",
        "retrieval_failures": [reason],
        "domains_queried": [],
        "n_total_hits": 0,
        "retrieval_time_s": 0,
    }


# ── Convenience: build policy context from local corpus ──

def build_policy_context_from_local(
    evidence_package: dict,
    jurisdiction: str = "Australia",
    top_k: int = 5,
    routing_mode: str = "jurisdiction_routed",
) -> dict:
    """Build policy_context using the local file-based corpus.

    Falls back to the hardcoded corpus if the local corpus is not found,
    and to a stub fallback if neither is available.
    """
    corpus = load_local_corpus()
    if corpus is not None:
        logger.info("Using local file-based policy corpus.")
        return build_policy_context(evidence_package, corpus, jurisdiction, top_k, routing_mode=routing_mode)

    logger.info("Local corpus unavailable; falling back to hardcoded corpus.")
    try:
        corpus = build_australian_corpus()
        return build_policy_context(evidence_package, corpus, jurisdiction, top_k, routing_mode=routing_mode)
    except Exception as exc:
        logger.warning("Hardcoded corpus also failed: %s", exc)
        return build_policy_context_fallback(jurisdiction, reason=str(exc), routing_mode=routing_mode)


# ── Compliance Gap Detection ──

def detect_compliance_gaps(evidence_package: dict, policy_context: dict) -> list[dict]:
    """Deterministic compliance gap detection from policy hits vs evidence fields."""
    gaps = []
    gap_id = 0

    meta = evidence_package.get("metadata_availability", {})
    hits = policy_context.get("retrieved_hits", [])

    for hit in hits:
        if hit.get("obligation_level") == "mandatory":
            # Check if required evidence fields are present
            if meta.get("bms_software_version") == "unavailable" and "warranty" in hit.get("support_role", ""):
                gap_id += 1
                gaps.append({
                    "gap_id": f"GAP_{gap_id:03d}",
                    "gap_type": "missing_metadata",
                    "required_field": "bms_software_version",
                    "current_status": "unavailable",
                    "linked_policy_refs": [hit["chunk_id"]],
                    "severity": "MEDIUM",
                    "blocks_decision_type": "warranty_attribution",
                    "recommended_next_step": "Obtain BMS software version before making warranty-relevant attribution statements.",
                })

            if meta.get("balancing_state") == "unavailable" and "warranty" in hit.get("support_role", ""):
                gap_id += 1
                gaps.append({
                    "gap_id": f"GAP_{gap_id:03d}",
                    "gap_type": "missing_metadata",
                    "required_field": "balancing_state",
                    "current_status": "unavailable",
                    "linked_policy_refs": [hit["chunk_id"]],
                    "severity": "MEDIUM",
                    "blocks_decision_type": "warranty_attribution",
                    "recommended_next_step": "Obtain cell balancing state data before warranty-level decision making.",
                })

    # Deduplicate by required_field
    seen = set()
    unique_gaps = []
    for g in gaps:
        if g["required_field"] not in seen:
            seen.add(g["required_field"])
            unique_gaps.append(g)

    return unique_gaps
