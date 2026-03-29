#!/usr/bin/env python3
"""One-time offline Australian government policy corpus builder.

Fetches (or synthesises) Australian policy documents relevant to EV battery
health audits, structures them into citation-aware chunks, embeds them using
pplx-embed-context-v1-0.6b, and writes a persistent local index to
data/policy_corpus/.

The Audit Agent reads this corpus at runtime -- it never crawls.

Usage:
    python scripts/build_policy_corpus.py           # direct invocation
    python -m scripts.build_policy_corpus           # from project root

Output files:
    data/policy_corpus/raw/<source_id>.json    -- raw snapshot per source
    data/policy_corpus/raw/<source_id>.html    -- fetched HTML (if available)
    data/policy_corpus/index.json              -- chunk metadata index
    data/policy_corpus/embeddings.npy          -- embedding matrix
    data/policy_corpus/manifest.json           -- corpus manifest
"""
from __future__ import annotations

import datetime
import hashlib
import json
import logging
import re
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path
from typing import Any

import numpy as np

try:
    from tqdm.auto import tqdm
except Exception:  # pragma: no cover - fallback when tqdm is unavailable
    def tqdm(iterable=None, *args, **kwargs):
        return iterable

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
        model = SentenceTransformer(
            _EMBED_MODEL_NAME,
            trust_remote_code=True,
            model_kwargs={"trust_remote_code": True},
            tokenizer_kwargs={"trust_remote_code": True},
        )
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
        return model.encode(texts, normalize_embeddings=True, show_progress_bar=True)
    except Exception as exc:
        logger.warning("Embedding failed: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Authority level lookup
# ---------------------------------------------------------------------------
AUTHORITY_LEVELS: dict[str, int] = {
    "statute": 1,
    "regulation": 1,
    "mandatory_standard": 2,
    "standard": 2,
    "regulator_guidance": 3,
    "product_safety_notice": 3,
    "government_program_rule": 4,
    "industry_scheme_rule": 5,
    "informational_guidance": 6,
}

# ---------------------------------------------------------------------------
# SOURCE_REGISTRY -- 12 seed sources
# ---------------------------------------------------------------------------
# Each entry has: source_id, title, source_url, jurisdiction, issuing_body,
# document_type, authority_level, domain_tags, fetch_mode, enabled.
# The "sections" list holds synthetic provision-level chunks derived from
# well-known sections of Australian public law and regulatory guidance.

SOURCE_REGISTRY: list[dict[str, Any]] = [
    # ── 1. Competition and Consumer Act 2010 / Australian Consumer Law ──
    {
        "source_id": "ACL_2010",
        "doc_id": "ACL_2010",
        "title": "Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)",
        "source_url": "https://www.legislation.gov.au/C2004A00109/2022-07-01/text",
        "jurisdiction": "Australia",
        "issuing_body": "Australian Parliament",
        "document_type": "statute",
        "authority_level": 1,
        "domain_tags": ["consumer_disclosure", "warranty_support"],
        "fetch_mode": "web",
        "enabled": True,
        "effective_date": "2010-01-01",
        "version_or_revision": "2022-07-01",
        "accessed_at": "",
        "sections": [
            {
                "citation": "s54",
                "heading": "Guarantee as to acceptable quality",
                "text": (
                    "Section 54 of the Australian Consumer Law provides that goods "
                    "supplied to a consumer must be of acceptable quality. Goods are "
                    "of acceptable quality if they are fit for all the purposes for "
                    "which goods of that kind are commonly supplied, acceptable in "
                    "appearance and finish, free from defects, safe, and durable. "
                    "A reasonable consumer would regard them as acceptable having "
                    "regard to the nature of the goods, the price, any statements "
                    "made about the goods on packaging or labels, and any "
                    "representation made about the goods by the supplier or "
                    "manufacturer. For EV batteries, this means the battery must "
                    "perform within reasonable expectations for its age and price."
                ),
                "domain_tags": ["consumer_disclosure", "warranty_support"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
            {
                "citation": "s55",
                "heading": "Guarantee as to fitness for any disclosed purpose",
                "text": (
                    "Section 55 of the Australian Consumer Law guarantees that if "
                    "a consumer makes known to the supplier any particular purpose "
                    "for which goods are being acquired, the goods supplied are "
                    "reasonably fit for that purpose, whether or not that is a "
                    "purpose for which such goods are commonly supplied. If an EV "
                    "is purchased with representations about range or battery "
                    "capacity, the battery must be fit for the purpose of achieving "
                    "those representations."
                ),
                "domain_tags": ["consumer_disclosure", "warranty_support"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
            {
                "citation": "s56",
                "heading": "Guarantee relating to the supply of goods by description",
                "text": (
                    "Section 56 of the Australian Consumer Law provides that if "
                    "goods are supplied by description to a consumer, there is a "
                    "guarantee that the goods correspond with the description. A "
                    "supply of goods is not prevented from being a supply by "
                    "description only because, having been exposed for sale, they "
                    "are selected by the consumer. This includes battery health "
                    "and state-of-health disclosures provided at the point of sale "
                    "of a used electric vehicle."
                ),
                "domain_tags": ["consumer_disclosure"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
            {
                "citation": "s259",
                "heading": "Rights to damages -- loss or damage suffered by consumer",
                "text": (
                    "Section 259 of the Australian Consumer Law provides that if "
                    "a guarantee applying to a supply of goods is not complied "
                    "with, the consumer may recover damages from the supplier for "
                    "any reduction in value of the goods below the price paid, and "
                    "for any loss or damage suffered by the consumer because of "
                    "the failure to comply with the guarantee, provided the loss "
                    "or damage was reasonably foreseeable as a result of such a "
                    "failure."
                ),
                "domain_tags": ["warranty_support"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
            {
                "citation": "s271",
                "heading": "Indemnification of suppliers by manufacturers",
                "text": (
                    "Section 271 of the Australian Consumer Law provides that if "
                    "a consumer is entitled to recover damages from a supplier "
                    "because of a failure to comply with a guarantee under "
                    "Subdivision A of Division 1 of Part 5-4, the supplier may, "
                    "subject to certain conditions, recover from the manufacturer "
                    "an amount equal to the amount the supplier was liable to pay "
                    "the consumer. This creates an indemnification chain from "
                    "dealer to OEM for battery defects originating in manufacture."
                ),
                "domain_tags": ["warranty_support"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
        ],
    },
    # ── 2. ACCC: New and second-hand cars ──
    {
        "source_id": "ACCC_CARS",
        "doc_id": "ACCC_CARS",
        "title": "ACCC Guidance: New and second-hand cars",
        "source_url": "https://www.accc.gov.au/business/specific-products-and-activities/buying-hiring-and-repairing-cars",
        "jurisdiction": "Australia",
        "issuing_body": "Australian Competition and Consumer Commission",
        "document_type": "regulator_guidance",
        "authority_level": 3,
        "domain_tags": ["consumer_disclosure", "warranty_support"],
        "fetch_mode": "web",
        "enabled": True,
        "effective_date": "2023-01-01",
        "version_or_revision": "2024",
        "accessed_at": "",
        "sections": [
            {
                "citation": "guidance_1",
                "heading": "Second-hand car disclosures",
                "text": (
                    "The ACCC advises that dealers must not make false or "
                    "misleading representations about the quality, value, or "
                    "history of a vehicle. Battery health information, if "
                    "provided, must be accurate and not misleading. Failing to "
                    "disclose known defects, including known battery degradation "
                    "significantly below expectations, may constitute misleading "
                    "conduct under the Australian Consumer Law."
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
                    "vehicles purchased from a dealer. The ACCC guidance states "
                    "that the battery, as a major component, must be of "
                    "acceptable quality relative to the age, price, and condition "
                    "of the vehicle. The guarantees do not apply to private sales."
                ),
                "domain_tags": ["warranty_support"],
                "obligation_level": "recommended",
                "human_review_required": True,
            },
        ],
    },
    # ── 3. Road Vehicle Standards Act 2018 ──
    {
        "source_id": "RVSA_2018",
        "doc_id": "RVSA_2018",
        "title": "Road Vehicle Standards Act 2018",
        "source_url": "https://www.legislation.gov.au/Series/C2021C00555",
        "jurisdiction": "Australia",
        "issuing_body": "Australian Parliament",
        "document_type": "statute",
        "authority_level": 1,
        "domain_tags": ["battery_safety"],
        "fetch_mode": "web",
        "enabled": True,
        "effective_date": "2018-12-10",
        "version_or_revision": "2021",
        "accessed_at": "",
        "sections": [
            {
                "citation": "s10",
                "heading": "Entry of road vehicles on the Register of Approved Vehicles",
                "text": (
                    "Section 10 of the Road Vehicle Standards Act 2018 provides "
                    "that road vehicles entered on the Register of Approved "
                    "Vehicles must comply with applicable national road vehicle "
                    "standards. For electric vehicles, this includes battery "
                    "system safety and performance requirements set out in "
                    "Australian Design Rules (ADRs). A vehicle with a battery "
                    "that no longer meets safety standards may be ineligible for "
                    "registration transfer in some jurisdictions."
                ),
                "domain_tags": ["battery_safety"],
                "obligation_level": "mandatory",
                "human_review_required": False,
            },
        ],
    },
    # ── 4. Work Health and Safety Act 2011 ──
    {
        "source_id": "WHS_ACT_2011",
        "doc_id": "WHS_ACT_2011",
        "title": "Work Health and Safety Act 2011",
        "source_url": "https://www.legislation.gov.au/C2011A00137",
        "jurisdiction": "Australia",
        "issuing_body": "Australian Parliament",
        "document_type": "statute",
        "authority_level": 1,
        "domain_tags": ["battery_safety"],
        "fetch_mode": "web",
        "enabled": True,
        "effective_date": "2011-01-01",
        "version_or_revision": "2024",
        "accessed_at": "",
        "sections": [
            {
                "citation": "s19",
                "heading": "Primary duty of care",
                "text": (
                    "Section 19 of the Work Health and Safety Act 2011 imposes "
                    "a primary duty of care on a person conducting a business or "
                    "undertaking (PCBU) to ensure, so far as is reasonably "
                    "practicable, the health and safety of workers and other "
                    "persons who may be affected by the carrying out of work. "
                    "This includes managing risks from lithium-ion battery "
                    "storage, charging, handling, and disposal in workplace "
                    "settings such as dealerships, workshops, and fleet depots."
                ),
                "domain_tags": ["battery_safety", "transport_and_storage"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
        ],
    },
    # ── 5. Work Health and Safety Regulations 2011 ──
    {
        "source_id": "WHS_REG_2011",
        "doc_id": "WHS_REG_2011",
        "title": "Work Health and Safety Regulations 2011",
        "source_url": "https://www.legislation.gov.au/F2011L02664/latest/text",
        "jurisdiction": "Australia",
        "issuing_body": "Australian Parliament",
        "document_type": "regulation",
        "authority_level": 1,
        "domain_tags": ["battery_safety"],
        "fetch_mode": "web",
        "enabled": True,
        "effective_date": "2011-01-01",
        "version_or_revision": "2024",
        "accessed_at": "",
        "sections": [
            {
                "citation": "Part 7.1",
                "heading": "Hazardous chemicals -- general provisions (batteries as hazardous chemicals)",
                "text": (
                    "Part 7.1 of the Work Health and Safety Regulations 2011 "
                    "regulates the use, handling, and storage of hazardous "
                    "chemicals at workplaces. Lithium-ion batteries contain "
                    "hazardous substances including lithium salts and organic "
                    "electrolytes. A PCBU must ensure that hazardous chemicals "
                    "are correctly identified, labelled, and stored in accordance "
                    "with the Globally Harmonized System of Classification and "
                    "Labelling of Chemicals (GHS). Safety data sheets must be "
                    "available and workers must be trained in safe handling. "
                    "Specific requirements apply when batteries are damaged, "
                    "swollen, or showing signs of thermal runaway risk."
                ),
                "domain_tags": ["battery_safety"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
        ],
    },
    # ── 6. Australian Dangerous Goods Code ──
    {
        "source_id": "ADG_CODE",
        "doc_id": "ADG_CODE",
        "title": "Australian Dangerous Goods Code",
        "source_url": "https://www.ntc.gov.au/codes-and-guidelines/australian-dangerous-goods-code",
        "jurisdiction": "Australia",
        "issuing_body": "National Transport Commission",
        "document_type": "mandatory_standard",
        "authority_level": 2,
        "domain_tags": ["battery_safety"],
        "fetch_mode": "web",
        "enabled": True,
        "effective_date": "2022-01-01",
        "version_or_revision": "7.8",
        "accessed_at": "",
        "sections": [
            {
                "citation": "Chapter 9.3",
                "heading": "Lithium batteries -- Class 9 miscellaneous dangerous goods",
                "text": (
                    "Chapter 9.3 of the Australian Dangerous Goods Code classifies "
                    "lithium-ion batteries as Class 9 miscellaneous dangerous goods "
                    "(UN 3481 for batteries packed with or contained in equipment). "
                    "Transport, packaging, and labeling requirements apply under "
                    "special provisions SP 188, SP 230, and SP 376. Damaged, "
                    "defective, or recalled lithium batteries must be transported "
                    "under special provision SP 376 with additional safety measures "
                    "including fireproof packaging and notification to the transport "
                    "authority. Batteries with a state of health indicating "
                    "significant internal degradation may fall under the defective "
                    "category."
                ),
                "domain_tags": ["transport_and_storage", "battery_safety"],
                "obligation_level": "mandatory",
                "human_review_required": False,
            },
        ],
    },
    # ── 7. Recycling and Waste Reduction Act 2020 ──
    {
        "source_id": "RWRA_2020",
        "doc_id": "RWRA_2020",
        "title": "Recycling and Waste Reduction Act 2020",
        "source_url": "https://www.legislation.gov.au/C2020A00119/latest",
        "jurisdiction": "Australia",
        "issuing_body": "Australian Parliament",
        "document_type": "statute",
        "authority_level": 1,
        "domain_tags": ["battery_safety"],
        "fetch_mode": "web",
        "enabled": True,
        "effective_date": "2020-12-16",
        "version_or_revision": "2024",
        "accessed_at": "",
        "sections": [
            {
                "citation": "Part 3",
                "heading": "Product stewardship",
                "text": (
                    "Part 3 of the Recycling and Waste Reduction Act 2020 "
                    "establishes a framework for product stewardship. Products "
                    "that have a significant impact on the environment at "
                    "end-of-life may be subject to voluntary, co-regulatory, or "
                    "mandatory product stewardship obligations. The Minister may "
                    "declare a class of products to be subject to mandatory "
                    "product stewardship if voluntary arrangements are inadequate. "
                    "Batteries, including lithium-ion batteries used in electric "
                    "vehicles, are identified as a priority product. "
                    "Manufacturers and importers may need to participate in "
                    "approved stewardship schemes, fund collection and recycling "
                    "infrastructure, and report on outcomes."
                ),
                "domain_tags": ["recycling_and_end_of_life", "battery_safety"],
                "obligation_level": "mandatory",
                "human_review_required": False,
            },
        ],
    },
    # ── 8. DCCEEW Product stewardship ──
    {
        "source_id": "DCCEEW_STEWARDSHIP",
        "doc_id": "DCCEEW_STEWARDSHIP",
        "title": "DCCEEW Product Stewardship for Batteries",
        "source_url": "https://www.dcceew.gov.au/environment/protection/waste/product-stewardship",
        "jurisdiction": "Australia",
        "issuing_body": "Department of Climate Change, Energy, the Environment and Water",
        "document_type": "government_program_rule",
        "authority_level": 4,
        "domain_tags": ["battery_safety"],
        "fetch_mode": "web",
        "enabled": True,
        "effective_date": "2023-01-01",
        "version_or_revision": "2024",
        "accessed_at": "",
        "sections": [
            {
                "citation": "program_1",
                "heading": "Battery product stewardship program framework",
                "text": (
                    "The Department of Climate Change, Energy, the Environment "
                    "and Water (DCCEEW) administers product stewardship under the "
                    "Recycling and Waste Reduction Act 2020. For batteries, the "
                    "DCCEEW has recognised the B-cycle scheme as the national "
                    "battery stewardship arrangement. Liable parties including "
                    "manufacturers, importers, and distributors who place batteries "
                    "on the Australian market may be required to join an accredited "
                    "stewardship arrangement. The framework covers collection, "
                    "transport, recycling, and safe disposal of end-of-life "
                    "batteries, with particular attention to lithium-ion chemistry "
                    "due to fire and environmental risks."
                ),
                "domain_tags": ["battery_safety", "recycling_and_end_of_life"],
                "obligation_level": "mandatory",
                "human_review_required": False,
            },
        ],
    },
    # ── 9. DCCEEW Cheaper Home Batteries ──
    {
        "source_id": "CHB_PROGRAM",
        "doc_id": "CHB_PROGRAM",
        "title": "Cheaper Home Batteries Program",
        "source_url": "https://www.dcceew.gov.au/energy/programs/cheaper-home-batteries/eligibility-information",
        "jurisdiction": "Australia",
        "issuing_body": "Department of Climate Change, Energy, the Environment and Water",
        "document_type": "government_program_rule",
        "authority_level": 4,
        "domain_tags": ["battery_safety", "warranty_support"],
        "fetch_mode": "web",
        "enabled": True,
        "effective_date": "2024-01-01",
        "version_or_revision": "2024",
        "accessed_at": "",
        "sections": [
            {
                "citation": "eligibility_1",
                "heading": "Battery eligibility requirements",
                "text": (
                    "To be eligible for the Cheaper Home Batteries subsidy, "
                    "batteries must be listed on the Clean Energy Council (CEC) "
                    "approved products list. Batteries must meet relevant "
                    "Australian Standards for safety and performance, including "
                    "AS/NZS 5139 for installation and IEC 62619 for battery "
                    "safety. Installation must be performed by a CEC-accredited "
                    "installer. Second-life EV batteries are not currently "
                    "eligible unless they carry CEC approval and meet all "
                    "applicable standards."
                ),
                "domain_tags": ["battery_safety", "warranty_support", "installation_and_stationary_use"],
                "obligation_level": "mandatory",
                "human_review_required": False,
            },
        ],
    },
    # ── 10. Clean Energy Council Approved batteries ──
    {
        "source_id": "CEC_APPROVED",
        "doc_id": "CEC_APPROVED",
        "title": "Clean Energy Council Approved Batteries",
        "source_url": "https://cleanenergycouncil.org.au/industry-programs/products-program/batteries",
        "jurisdiction": "Australia",
        "issuing_body": "Clean Energy Council",
        "document_type": "industry_scheme_rule",
        "authority_level": 5,
        "domain_tags": ["battery_safety"],
        "fetch_mode": "web",
        "enabled": True,
        "effective_date": "2023-01-01",
        "version_or_revision": "2024",
        "accessed_at": "",
        "sections": [
            {
                "citation": "approval_1",
                "heading": "Battery approval criteria",
                "text": (
                    "Batteries approved by the Clean Energy Council must "
                    "demonstrate compliance with IEC 62619 or equivalent safety "
                    "standards. Performance testing, quality documentation, and "
                    "a minimum 10-year warranty are required for product listing. "
                    "SOH reporting is not currently a mandatory requirement for "
                    "CEC listing but may become relevant for second-life "
                    "applications. Products must be retested periodically to "
                    "maintain listing."
                ),
                "domain_tags": ["installation_and_stationary_use", "battery_safety"],
                "obligation_level": "recommended",
                "human_review_required": False,
            },
        ],
    },
    # ── 11. Product Safety Australia battery notices ──
    {
        "source_id": "PSA_BATTERIES",
        "doc_id": "PSA_BATTERIES",
        "title": "Product Safety Australia: Battery Safety Notices",
        "source_url": "https://www.productsafety.gov.au/products/electronics-technology/batteries",
        "jurisdiction": "Australia",
        "issuing_body": "ACCC Product Safety",
        "document_type": "product_safety_notice",
        "authority_level": 3,
        "domain_tags": ["battery_safety"],
        "fetch_mode": "web",
        "enabled": True,
        "effective_date": "2024-01-01",
        "version_or_revision": "2024",
        "accessed_at": "",
        "sections": [
            {
                "citation": "safety_notice_1",
                "heading": "Lithium-ion battery safety notices and recalls",
                "text": (
                    "Product Safety Australia publishes mandatory safety notices "
                    "and recall information for lithium-ion batteries. Suppliers "
                    "have a mandatory reporting obligation under Part 3 of the "
                    "Australian Consumer Law for products associated with serious "
                    "injury or death. Lithium-ion batteries can pose fire and "
                    "explosion risks if damaged, defective, or improperly used. "
                    "Suppliers must ensure batteries meet applicable safety "
                    "standards. Consumers should be warned about risks associated "
                    "with damaged or degraded batteries. Products subject to a "
                    "recall must not be sold or offered for sale."
                ),
                "domain_tags": ["battery_safety", "product_recall_and_product_safety"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
        ],
    },
    # ── 12. B-cycle battery stewardship ──
    {
        "source_id": "BCYCLE",
        "doc_id": "BCYCLE",
        "title": "B-cycle Battery Stewardship Scheme",
        "source_url": "https://bcycle.com.au/",
        "jurisdiction": "Australia",
        "issuing_body": "Battery Stewardship Council",
        "document_type": "industry_scheme_rule",
        "authority_level": 5,
        "domain_tags": ["battery_safety"],
        "fetch_mode": "web",
        "enabled": True,
        "effective_date": "2022-01-01",
        "version_or_revision": "2024",
        "accessed_at": "",
        "sections": [
            {
                "citation": "scheme_1",
                "heading": "Battery collection and recycling obligations",
                "text": (
                    "B-cycle is Australia's national battery stewardship scheme, "
                    "accredited under the Recycling and Waste Reduction Act 2020. "
                    "Participating manufacturers and importers fund the collection "
                    "and recycling of used batteries through a levy system. "
                    "End-of-life batteries should be returned through approved "
                    "collection points -- over 6,000 drop-off locations nationally. "
                    "The scheme covers all battery chemistries including lithium-ion. "
                    "EV traction batteries are expected to be covered under expanded "
                    "stewardship arrangements as volumes increase."
                ),
                "domain_tags": ["recycling_and_end_of_life", "battery_safety"],
                "obligation_level": "recommended",
                "human_review_required": False,
            },
        ],
    },
]

SOURCE_REGISTRY += [
    {
        "source_id": "CN_AUTO_THREE_GUARANTEE",
        "doc_id": "CN_AUTO_THREE_GUARANTEE",
        "title": "Regulation on Repair, Replacement and Return Liability for Household Automotive Products",
        "source_url": "https://www.gov.cn/flfg/2013-01/15/content_2312609.htm",
        "jurisdiction": "China",
        "issuing_body": "State Council / AQSIQ publication via State Council portal",
        "document_type": "statute",
        "authority_level": 1,
        "domain_tags": ["consumer_disclosure", "warranty_support"],
        "fetch_mode": "web",
        "enabled": True,
        "effective_date": "2013-10-01",
        "version_or_revision": "2013",
        "accessed_at": "",
        "sections": [
            {
                "citation": "art_1",
                "heading": "Consumer protection and three-guarantee responsibility",
                "text": (
                    "China's household vehicle three-guarantee regulation requires sellers, repairers, and manufacturers "
                    "to honor repair, replacement, and return obligations for household automotive products. "
                    "For battery-health audits, this creates a governance basis for warranty-facing statements: the report "
                    "should clearly separate operational findings from conclusions that would trigger repair, replacement, "
                    "or return responsibility."
                ),
                "domain_tags": ["consumer_disclosure", "warranty_support"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
            {
                "citation": "art_8",
                "heading": "Information disclosure and record-keeping expectations",
                "text": (
                    "The regulation expects automotive product operators to maintain service records and provide accurate product information "
                    "to consumers. In battery-health reporting, missing key diagnostic metadata should be disclosed as a limitation rather than "
                    "used to support warranty-grade conclusions."
                ),
                "domain_tags": ["consumer_disclosure", "warranty_support"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
        ],
    },
    {
        "source_id": "CN_GB38031_INTERP",
        "doc_id": "CN_GB38031_INTERP",
        "title": "MIIT Interpretation of GB 38031-2025 Safety Requirements for Power Batteries for Electric Vehicles",
        "source_url": "https://www.miit.gov.cn/jgsj/zbys/qcgy/art/2025/art_7148fc8feb2f489a81f6bd26d0751210.html",
        "jurisdiction": "China",
        "issuing_body": "Ministry of Industry and Information Technology",
        "document_type": "regulator_guidance",
        "authority_level": 3,
        "domain_tags": ["battery_safety", "product_recall_and_product_safety"],
        "fetch_mode": "web",
        "enabled": True,
        "effective_date": "2025-03-28",
        "version_or_revision": "2025",
        "accessed_at": "",
        "sections": [
            {
                "citation": "interp_1",
                "heading": "Thermal runaway and safety event prevention",
                "text": (
                    "The MIIT interpretation of GB 38031-2025 emphasizes that traction-battery safety management must prevent thermal runaway, "
                    "internal short-circuit propagation, and hazardous events across the battery system. For audit reports, safety flags, abnormal "
                    "temperature behavior, and severe quality warnings should be escalated as safety-relevant evidence rather than treated as routine variance."
                ),
                "domain_tags": ["battery_safety", "product_recall_and_product_safety"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
            {
                "citation": "interp_2",
                "heading": "Evidence sufficiency for safety-facing conclusions",
                "text": (
                    "The interpretation stresses test evidence, traceability, and system-level verification for battery safety claims. "
                    "Battery audit conclusions that imply safety compliance should therefore be supported by explicit evidence references and should downgrade "
                    "decision use when critical metadata or quality signals are missing."
                ),
                "domain_tags": ["battery_safety"],
                "obligation_level": "mandatory",
                "human_review_required": True,
            },
        ],
    },
    {
        "source_id": "CN_BATTERY_TRACEABILITY",
        "doc_id": "CN_BATTERY_TRACEABILITY",
        "title": "Interim Provisions on Traceability Management for Recycling and Utilization of Power Batteries for New Energy Vehicles (draft official text)",
        "source_url": "https://www.miit.gov.cn/n1146295/n7281310/c7293615/part/7293619.pdf",
        "jurisdiction": "China",
        "issuing_body": "Ministry of Industry and Information Technology",
        "document_type": "regulator_guidance",
        "authority_level": 3,
        "domain_tags": ["consumer_disclosure", "warranty_support", "recycling_and_end_of_life"],
        "fetch_mode": "web",
        "enabled": True,
        "effective_date": "2018-02-26",
        "version_or_revision": "draft / official consultation text",
        "accessed_at": "",
        "sections": [
            {
                "citation": "trace_1",
                "heading": "Traceability records across the battery lifecycle",
                "text": (
                    "The MIIT traceability provisions require lifecycle records for new-energy-vehicle power batteries, including key identifiers, "
                    "flow information, and recycling-linked traceability data. For battery-health audits, report authority increases when the diagnostic "
                    "record can be tied to identifiable metadata and decreases when required lifecycle metadata is unavailable."
                ),
                "domain_tags": ["consumer_disclosure", "warranty_support"],
                "obligation_level": "recommended",
                "human_review_required": True,
            },
            {
                "citation": "trace_2",
                "heading": "Limitations when traceability evidence is incomplete",
                "text": (
                    "Where lifecycle traceability information is incomplete, downstream actors should avoid overstating compliance or disposal conclusions. "
                    "This supports decision-gating language in audit reports: missing software version or balancing metadata should block stronger warranty or compliance assertions."
                ),
                "domain_tags": ["consumer_disclosure", "warranty_support", "recycling_and_end_of_life"],
                "obligation_level": "recommended",
                "human_review_required": True,
            },
        ],
    },
    {
        "source_id": "CN_BATTERY_RECYCLING_NORM",
        "doc_id": "CN_BATTERY_RECYCLING_NORM",
        "title": "NEV Retired Power Battery Comprehensive Utilization Industry Norm Conditions",
        "source_url": "https://www.miit.gov.cn/cms_files/filemanager/1226211233/attach/202410/8cee9eb9b5af4f7a8bb05880e552ac66.pdf",
        "jurisdiction": "China",
        "issuing_body": "Ministry of Industry and Information Technology",
        "document_type": "regulator_guidance",
        "authority_level": 3,
        "domain_tags": ["recycling_and_end_of_life", "battery_safety"],
        "fetch_mode": "web",
        "enabled": True,
        "effective_date": "2024-10-01",
        "version_or_revision": "2024",
        "accessed_at": "",
        "sections": [
            {
                "citation": "recycle_1",
                "heading": "Retired battery handling and utilization requirements",
                "text": (
                    "The industry norm conditions for retired NEV power batteries emphasize traceable collection, safe handling, and compliant comprehensive utilization. "
                    "Battery-health audit reports that discuss second-life suitability or end-of-life handling should therefore explicitly separate present-state SOH evidence "
                    "from recycling or disposition recommendations."
                ),
                "domain_tags": ["recycling_and_end_of_life", "battery_safety"],
                "obligation_level": "recommended",
                "human_review_required": True,
            },
        ],
    },
]


# ---------------------------------------------------------------------------
# Web fetch -- best-effort, fails gracefully to synthetic chunks
# ---------------------------------------------------------------------------
_USER_AGENT = (
    "Mozilla/5.0 (compatible; BatteryClawCorpusBuilder/1.0; "
    "+https://github.com/battery-claw)"
)


def _try_fetch_web(source: dict) -> str | None:
    """Try to fetch HTML content from source_url.  Returns text or None."""
    url = source["source_url"]
    raw_html_path = _RAW_DIR / f"{source['source_id']}.html"

    # Use cached file if it exists (offline mode)
    if raw_html_path.exists():
        logger.info("  Using cached HTML for %s", source["source_id"])
        return raw_html_path.read_text(encoding="utf-8", errors="replace")

    logger.info("  Attempting web fetch: %s", url)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
        with urllib.request.urlopen(req, timeout=15) as resp:
            content = resp.read().decode("utf-8", errors="replace")
        # Cache for offline re-runs
        raw_html_path.write_text(content, encoding="utf-8")
        logger.info("  Fetched %d chars from %s", len(content), url)
        return content
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, TimeoutError) as exc:
        logger.info("  Fetch failed for %s: %s (will use synthetic chunks)", source["source_id"], exc)
        return None


def _try_parse_legislation_sections(html: str) -> list[dict] | None:
    """Attempt to extract sections from legislation.gov.au HTML.

    Looks for patterns like 'Section 54', 'Part 3', 'Division 2' etc.
    Returns a list of {citation, heading, text} dicts, or None if parsing
    yields nothing useful.
    """
    # Strip HTML tags for text extraction
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text).strip()

    if len(text) < 200:
        return None

    # Try to split by section headings
    pattern = r"((?:Section|Part|Division)\s+\d+[\w.]*)"
    parts = re.split(pattern, text, flags=re.IGNORECASE)

    if len(parts) < 3:
        return None

    sections = []
    for i in range(1, len(parts) - 1, 2):
        citation = parts[i].strip()
        body = parts[i + 1].strip()[:500]  # cap length
        if len(body) > 50:
            sections.append({
                "citation": citation.lower().replace(" ", "_"),
                "heading": citation,
                "text": body,
            })

    return sections if sections else None


# ---------------------------------------------------------------------------
# Corpus build pipeline
# ---------------------------------------------------------------------------

def _write_raw_snapshots(sources: list[dict]) -> None:
    """Write one raw JSON snapshot per source document."""
    _RAW_DIR.mkdir(parents=True, exist_ok=True)
    for src in tqdm(sources, desc="Write raw snapshots", leave=False):
        path = _RAW_DIR / f"{src['source_id']}.json"
        with open(path, "w") as fh:
            json.dump(src, fh, indent=2, ensure_ascii=False)
    logger.info("Wrote %d raw snapshot files to %s", len(sources), _RAW_DIR)


def _fetch_and_enrich_sources(sources: list[dict]) -> list[dict]:
    """For each enabled source, try web fetch. Update accessed_at timestamp.

    If real content is fetched from a legislation site, attempt to parse
    sections from it.  Otherwise, keep synthetic sections from the registry.
    """
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    enriched = []
    for src in tqdm(sources, desc="Fetch policy sources", leave=False):
        if not src.get("enabled", True):
            logger.info("  Skipping disabled source: %s", src["source_id"])
            continue

        src = dict(src)  # shallow copy

        html = _try_fetch_web(src)
        if html is not None:
            src["accessed_at"] = now
            # Try to parse real sections from fetched HTML
            parsed = _try_parse_legislation_sections(html)
            if parsed:
                logger.info(
                    "  Parsed %d sections from live content for %s",
                    len(parsed), src["source_id"],
                )
                # Merge: keep synthetic sections, add any new ones from parse
                existing_citations = {s["citation"] for s in src["sections"]}
                for ps in parsed:
                    if ps["citation"] not in existing_citations:
                        ps.setdefault("domain_tags", src["domain_tags"])
                        ps.setdefault("obligation_level", "informational")
                        ps.setdefault("human_review_required", True)
                        src["sections"].append(ps)
            else:
                # Fetched but couldn't parse -- mark with a synthetic marker
                marker_path = _RAW_DIR / f"{src['source_id']}.synthetic_marker"
                marker_path.write_text(
                    f"Fetched HTML from {src['source_url']} at {now} but "
                    f"could not parse sections. Using synthetic chunks.\n"
                )
        else:
            # Could not fetch -- write synthetic marker
            src["accessed_at"] = now
            marker_path = _RAW_DIR / f"{src['source_id']}.synthetic_marker"
            marker_path.write_text(
                f"Could not fetch {src['source_url']} at {now}. "
                f"Using synthetic chunks from registry metadata.\n"
            )

        enriched.append(src)
    return enriched


def _parse_chunks(sources: list[dict]) -> list[dict]:
    """Parse sources into citation-aware chunk dicts (flat list)."""
    chunks: list[dict] = []
    global_order = 0
    for src in tqdm(sources, desc="Parse policy chunks", leave=False):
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
                "authority_level": src.get(
                    "authority_level",
                    AUTHORITY_LEVELS.get(src["document_type"], 6),
                ),
                "effective_date": src["effective_date"],
                "version_or_revision": src["version_or_revision"],
                "accessed_at": src.get("accessed_at", ""),
                "section_citation": sec["citation"],
                "section_heading": sec["heading"],
                "chunk_text": sec["text"],
                "chunk_order": global_order,
                "domain_tags": sec.get("domain_tags", src.get("domain_tags", [])),
                "obligation_level": sec.get("obligation_level", "informational"),
                "human_review_required": sec.get("human_review_required", False),
            })
            global_order += 1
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
    jurisdictions = sorted({s["jurisdiction"] for s in sources})
    manifest = {
        "corpus_version": "2.0.0",
        "corpus_built_at": now,
        "jurisdiction": "Australia+China" if len(jurisdictions) > 1 else jurisdictions[0],
        "jurisdictions": jurisdictions,
        "n_sources": len(sources),
        "n_chunks": build_info["n_chunks"],
        "doc_ids": doc_ids,
        "sources": [
            {
                "source_id": s["source_id"],
                "title": s["title"],
                "source_url": s["source_url"],
                "jurisdiction": s["jurisdiction"],
                "issuing_body": s["issuing_body"],
            }
            for s in sources
        ],
        "embeddings_available": build_info["embeddings_available"],
        "embedding_model": build_info["embedding_model"],
        "embedding_dim": build_info["embedding_dim"],
        "policy_index_version": "v3-au-cn-seed",
        "note": (
            "Advisory only. This corpus is a structured snapshot of publicly "
            "referenced Australian and Chinese policy sources relevant to battery "
            "health audits. It does not constitute legal advice."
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
    logger.info("=== Building policy corpus (Australia + China official sources) ===")

    enabled = [s for s in SOURCE_REGISTRY if s.get("enabled", True)]
    logger.info("Enabled sources: %d / %d", len(enabled), len(SOURCE_REGISTRY))

    # Step 1: attempt web fetch for each source (uses cache if available)
    logger.info("--- Step 1: Fetch / cache raw content ---")
    enriched = _fetch_and_enrich_sources(enabled)

    # Step 2: write raw JSON snapshots
    logger.info("--- Step 2: Write raw snapshots ---")
    _write_raw_snapshots(enriched)

    # Step 3: parse into citation-aware chunks
    logger.info("--- Step 3: Parse chunks ---")
    chunks = _parse_chunks(enriched)

    # Step 4: embed + save index
    logger.info("--- Step 4: Embed and save ---")
    build_info = _build_and_save(chunks)

    # Step 5: write manifest
    logger.info("--- Step 5: Write manifest ---")
    _write_manifest(enriched, build_info)

    logger.info(
        "=== Corpus build complete: %d sources, %d chunks, embeddings=%s ===",
        len(enriched),
        build_info["n_chunks"],
        build_info["embeddings_available"],
    )


if __name__ == "__main__":
    # Allow running from project root via `python scripts/build_policy_corpus.py`
    sys.path.insert(0, str(_PROJECT_ROOT / "src"))
    build_corpus()
