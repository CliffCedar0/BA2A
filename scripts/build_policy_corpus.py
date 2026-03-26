#!/usr/bin/env python3
"""One-time offline script: build the local policy corpus.

Reads seed data from the existing hardcoded Australian policy sources,
structures them into citation-aware chunks, embeds them using
pplx-embed-context-v1-0.6b (with graceful fallback), and writes a
persistent local index to data/policy_corpus/.

Usage:
    python -m scripts.build_policy_corpus          # from project root
    python scripts/build_policy_corpus.py           # direct invocation

Output files:
    data/policy_corpus/raw/<doc_id>.json       -- raw snapshot per source
    data/policy_corpus/index.json              -- chunk metadata index
    data/policy_corpus/embeddings.npy          -- embedding matrix (if model available)
    data/policy_corpus/manifest.json           -- corpus manifest
"""
from __future__ import annotations

import datetime
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

import numpy as np

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_CORPUS_DIR = _PROJECT_ROOT / "data" / "policy_corpus"
_RAW_DIR = _CORPUS_DIR / "raw"

_INDEX_PATH = _CORPUS_DIR / "index.json"
_EMBEDDINGS_PATH = _CORPUS_DIR / "embeddings.npy"
_MANIFEST_PATH = _CORPUS_DIR / "manifest.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Embedding helpers
# ---------------------------------------------------------------------------
_EMBED_MODEL_NAME = "perplexity-ai/pplx-embed-context-v1-0.6b"


def _try_load_embed_model():
    """Attempt to load the embedding model; return None on failure."""
    try:
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer(_EMBED_MODEL_NAME, trust_remote_code=True)
        logger.info("Loaded embedding model: %s", _EMBED_MODEL_NAME)
        return model
    except Exception as exc:
        logger.warning(
            "Embedding model unavailable (%s). Corpus will be saved without embeddings.",
            exc,
        )
        return None


def _embed_texts(model, texts: list[str]) -> np.ndarray | None:
    if model is None:
        return None
    try:
        return model.encode(texts, normalize_embeddings=True)
    except Exception as exc:
        logger.warning("Embedding failed: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Source registry  (~10 Australian policy sources)
# ---------------------------------------------------------------------------
# Each source uses the same seed content that was previously hardcoded in
# build_australian_corpus() inside policy_retrieval.py.  No live crawling.

AUTHORITY_LEVELS: dict[str, int] = {
    "statute": 1,
    "regulation": 1,
    "standard": 2,
    "regulator_guidance": 3,
    "government_program_rule": 4,
    "industry_scheme_rule": 5,
    "informational_guidance": 6,
}

SOURCE_REGISTRY: list[dict[str, Any]] = [
    {
        "doc_id": "ACL_2010",
        "title": "Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)",
        "source_url": "https://www.legislation.gov.au/C2004A00109/2022-07-01/text",
        "jurisdiction": "Australia",
        "issuing_body": "Australian Parliament",
        "document_type": "statute",
        "effective_date": "2010-01-01",
        "version_or_revision": "2022-07-01",
        "accessed_at": "2025-03-01",
        "sections": [
            {
                "citation": "s54",
                "heading": "Guarantee as to acceptable quality",
                "text": (
                    "Goods supplied to a consumer must be of acceptable quality. "
                    "Goods are of acceptable quality if they are fit for all the "
                    "purposes for which goods of that kind are commonly supplied, "
                    "acceptable in appearance and finish, free from defects, safe, "
                    "and durable. A reasonable consumer would regard them as "
                    "acceptable having regard to their nature and price."
                ),
                "domain_tags": ["consumer_disclosure", "warranty_support"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
            {
                "citation": "s55",
                "heading": "Guarantee as to fitness for any disclosed purpose",
                "text": (
                    "If a consumer makes known to the supplier any particular "
                    "purpose for which goods are being acquired, there is a "
                    "guarantee that the goods are reasonably fit for that purpose."
                ),
                "domain_tags": ["consumer_disclosure", "warranty_support"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
            {
                "citation": "s56",
                "heading": "Guarantee relating to the supply of goods by description",
                "text": (
                    "If goods are supplied by description, there is a guarantee "
                    "that the goods correspond with the description. This includes "
                    "battery health disclosures provided at point of sale."
                ),
                "domain_tags": ["consumer_disclosure"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
            {
                "citation": "s259",
                "heading": "Action against suppliers of goods",
                "text": (
                    "If a guarantee is not complied with, the consumer may recover "
                    "damages. The supplier is liable for damages suffered by the "
                    "consumer because of the failure to comply."
                ),
                "domain_tags": ["warranty_support"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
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
        "accessed_at": "2025-03-01",
        "sections": [
            {
                "citation": "guidance_1",
                "heading": "Second-hand car disclosures",
                "text": (
                    "Dealers must not make false or misleading representations "
                    "about the quality, value, or history of a vehicle. Battery "
                    "health information, if provided, must be accurate and not "
                    "misleading. Failing to disclose known defects may constitute "
                    "misleading conduct."
                ),
                "domain_tags": ["consumer_disclosure"],
                "obligation_level": "recommended",
                "human_review_required": True,
            },
            {
                "citation": "guidance_2",
                "heading": "Consumer guarantees for vehicles",
                "text": (
                    "Consumer guarantees apply to both new and second-hand "
                    "vehicles purchased from a dealer. The battery, as a "
                    "component, must be of acceptable quality relative to the "
                    "age, price, and condition of the vehicle."
                ),
                "domain_tags": ["warranty_support"],
                "obligation_level": "recommended",
                "human_review_required": True,
            },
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
        "accessed_at": "2025-03-01",
        "sections": [
            {
                "citation": "s10",
                "heading": "National road vehicle standards",
                "text": (
                    "Road vehicles must comply with applicable national road "
                    "vehicle standards. For electric vehicles, this includes "
                    "battery system safety and performance requirements."
                ),
                "domain_tags": ["battery_safety"],
                "obligation_level": "mandatory",
                "human_review_required": False,
            },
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
        "accessed_at": "2025-03-01",
        "sections": [
            {
                "citation": "s19",
                "heading": "Primary duty of care",
                "text": (
                    "A person conducting a business or undertaking must ensure, "
                    "so far as is reasonably practicable, the health and safety "
                    "of workers and others. This includes managing risks from "
                    "lithium-ion battery storage, charging, and handling in "
                    "workplace settings."
                ),
                "domain_tags": ["battery_safety", "transport_and_storage"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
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
        "accessed_at": "2025-03-01",
        "sections": [
            {
                "citation": "class_9",
                "heading": "Lithium-ion battery classification",
                "text": (
                    "Lithium-ion batteries are classified as Class 9 "
                    "miscellaneous dangerous goods. Transport, packaging, and "
                    "labeling requirements apply. Damaged or defective batteries "
                    "may require additional safety measures."
                ),
                "domain_tags": ["transport_and_storage", "battery_safety"],
                "obligation_level": "mandatory",
                "human_review_required": False,
            },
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
        "accessed_at": "2025-03-01",
        "sections": [
            {
                "citation": "part_4",
                "heading": "Product stewardship",
                "text": (
                    "Products with significant environmental impact at end-of-life "
                    "may be subject to product stewardship obligations. This "
                    "includes batteries. Manufacturers and importers may need to "
                    "participate in approved stewardship schemes."
                ),
                "domain_tags": ["recycling_and_end_of_life"],
                "obligation_level": "mandatory",
                "human_review_required": False,
            },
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
        "accessed_at": "2025-03-01",
        "sections": [
            {
                "citation": "scheme_1",
                "heading": "Battery collection and recycling obligations",
                "text": (
                    "B-cycle is Australia's national battery stewardship scheme. "
                    "Participating manufacturers and importers fund the collection "
                    "and recycling of used batteries. End-of-life batteries should "
                    "be returned through approved collection points."
                ),
                "domain_tags": ["recycling_and_end_of_life"],
                "obligation_level": "recommended",
                "human_review_required": False,
            },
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
        "accessed_at": "2025-03-01",
        "sections": [
            {
                "citation": "eligibility_1",
                "heading": "Battery eligibility requirements",
                "text": (
                    "To be eligible for the Cheaper Home Batteries subsidy, "
                    "batteries must be listed on the Clean Energy Council approved "
                    "products list. Batteries must meet relevant Australian "
                    "Standards for safety and performance. Installation must be "
                    "performed by a CEC-accredited installer."
                ),
                "domain_tags": ["installation_and_stationary_use"],
                "obligation_level": "mandatory",
                "human_review_required": False,
            },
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
        "accessed_at": "2025-03-01",
        "sections": [
            {
                "citation": "approval_1",
                "heading": "Battery approval criteria",
                "text": (
                    "Batteries approved by the Clean Energy Council must "
                    "demonstrate compliance with IEC 62619 or equivalent safety "
                    "standards. Performance testing and quality documentation are "
                    "required for product listing. SOH reporting is not currently "
                    "a mandatory requirement for CEC listing but may become "
                    "relevant for second-life applications."
                ),
                "domain_tags": ["installation_and_stationary_use", "battery_safety"],
                "obligation_level": "recommended",
                "human_review_required": False,
            },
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
        "accessed_at": "2025-03-01",
        "sections": [
            {
                "citation": "safety_1",
                "heading": "Lithium-ion battery safety guidance",
                "text": (
                    "Lithium-ion batteries can pose fire and explosion risks if "
                    "damaged, defective, or improperly used. Suppliers must ensure "
                    "batteries meet applicable safety standards. Consumers should "
                    "be warned about risks associated with damaged or degraded "
                    "batteries."
                ),
                "domain_tags": ["battery_safety", "product_recall_and_product_safety"],
                "obligation_level": "recommended",
                "human_review_required": True,
            },
        ],
    },
]

# ---------------------------------------------------------------------------
# Corpus build pipeline
# ---------------------------------------------------------------------------

def _write_raw_snapshots(sources: list[dict]) -> None:
    """Write one raw JSON snapshot per source document."""
    _RAW_DIR.mkdir(parents=True, exist_ok=True)
    for src in sources:
        path = _RAW_DIR / f"{src['doc_id']}.json"
        with open(path, "w") as fh:
            json.dump(src, fh, indent=2, ensure_ascii=False)
    logger.info("Wrote %d raw snapshot files to %s", len(sources), _RAW_DIR)


def _parse_chunks(sources: list[dict]) -> list[dict]:
    """Parse sources into citation-aware chunk dicts (flat list)."""
    chunks: list[dict] = []
    for src in sources:
        for sec in src["sections"]:
            chunk_id = f"{src['doc_id']}_{sec['citation']}"
            chunks.append({
                "doc_id": src["doc_id"],
                "chunk_id": chunk_id,
                "title": src["title"],
                "source_url": src["source_url"],
                "jurisdiction": src["jurisdiction"],
                "issuing_body": src["issuing_body"],
                "document_type": src["document_type"],
                "authority_level": AUTHORITY_LEVELS.get(src["document_type"], 6),
                "effective_date": src["effective_date"],
                "version_or_revision": src["version_or_revision"],
                "accessed_at": src.get("accessed_at", ""),
                "section_citation": sec["citation"],
                "section_heading": sec["heading"],
                "chunk_text": sec["text"],
                "domain_tags": sec["domain_tags"],
                "obligation_level": sec["obligation_level"],
                "human_review_required": sec["human_review_required"],
            })
    logger.info("Parsed %d citation-aware chunks from %d sources", len(chunks), len(sources))
    return chunks


def _build_and_save(chunks: list[dict]) -> dict:
    """Embed chunks, save index.json + embeddings.npy, return manifest info."""
    _CORPUS_DIR.mkdir(parents=True, exist_ok=True)

    # Try embedding
    model = _try_load_embed_model()
    texts = [c["chunk_text"] for c in chunks]
    embeddings = _embed_texts(model, texts)

    embeddings_available = embeddings is not None
    embedding_dim: int | None = None

    if embeddings_available:
        np.save(str(_EMBEDDINGS_PATH), embeddings)
        embedding_dim = int(embeddings.shape[1])
        logger.info(
            "Saved embeddings: shape=%s  ->  %s",
            embeddings.shape, _EMBEDDINGS_PATH,
        )
    else:
        # Remove stale embeddings file if present
        if _EMBEDDINGS_PATH.exists():
            _EMBEDDINGS_PATH.unlink()
        logger.info("No embeddings saved (model unavailable).")

    # Save chunk index (metadata only, no embeddings)
    with open(_INDEX_PATH, "w") as fh:
        json.dump(chunks, fh, indent=2, ensure_ascii=False)
    logger.info("Saved index: %d chunks  ->  %s", len(chunks), _INDEX_PATH)

    return {
        "n_chunks": len(chunks),
        "embeddings_available": embeddings_available,
        "embedding_model": _EMBED_MODEL_NAME if embeddings_available else None,
        "embedding_dim": embedding_dim,
    }


def _write_manifest(
    sources: list[dict],
    build_info: dict,
) -> None:
    """Write manifest.json with corpus metadata."""
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    doc_ids = [s["doc_id"] for s in sources]
    manifest = {
        "corpus_version": "1.0.0",
        "corpus_built_at": now,
        "jurisdiction": "Australia",
        "n_sources": len(sources),
        "n_chunks": build_info["n_chunks"],
        "doc_ids": doc_ids,
        "embeddings_available": build_info["embeddings_available"],
        "embedding_model": build_info["embedding_model"],
        "embedding_dim": build_info["embedding_dim"],
        "policy_index_version": "v1-au-seed",
        "note": (
            "Advisory only. This corpus is a structured snapshot of publicly "
            "referenced Australian policy sources relevant to battery health "
            "audits.  It does not constitute legal advice."
        ),
    }
    with open(_MANIFEST_PATH, "w") as fh:
        json.dump(manifest, fh, indent=2, ensure_ascii=False)
    logger.info("Wrote manifest  ->  %s", _MANIFEST_PATH)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def build_corpus() -> None:
    """Run the full corpus build pipeline."""
    logger.info("=== Building policy corpus ===")

    # Step 1: write raw snapshots
    _write_raw_snapshots(SOURCE_REGISTRY)

    # Step 2: parse into chunks
    chunks = _parse_chunks(SOURCE_REGISTRY)

    # Step 3: embed + save index
    build_info = _build_and_save(chunks)

    # Step 4: write manifest
    _write_manifest(SOURCE_REGISTRY, build_info)

    logger.info(
        "=== Corpus build complete: %d sources, %d chunks, embeddings=%s ===",
        len(SOURCE_REGISTRY),
        build_info["n_chunks"],
        build_info["embeddings_available"],
    )


if __name__ == "__main__":
    # Allow running from project root via `python scripts/build_policy_corpus.py`
    sys.path.insert(0, str(_PROJECT_ROOT / "src"))
    build_corpus()
