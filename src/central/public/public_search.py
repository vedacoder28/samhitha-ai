import re
from typing import Any, Optional
from src.central.public.medquad import MedquadDoc, get_medquad_collection, search_medquad
from src.central.public.pubmed import PubmedDoc, search_pubmed
from src.privacy.sanitizer import build_public_keywords, sanitize_query


def search_public(
    profile: dict[str, Any],
    message: str,
    requester_pii_values: Optional[Any] = None,
) -> dict[str, Any]:
    """Execute public literature search against PubMed and MedQuAD enforcing relevance gates."""
    # Step 1: Sanitize outbound message
    clean_message, removed_counts = sanitize_query(
        message, hospital_pii_values=requester_pii_values
    )

    # Step 2: Extract privacy-compliant clinical keywords (no demographics/IDs)
    keywords = build_public_keywords(profile, clean_message)

    pubmed_docs: list[PubmedDoc] = []
    pubmed_status = "ok"

    # Step 3: Search PubMed with relevance gating
    if keywords:
        raw_pubmed, p_stat = search_pubmed(keywords)
        pubmed_status = p_stat

        # PubMed Relevance gate: >= 2 keyword tokens of len >= 4 in title+abstract (>=1 if single keyword)
        valid_kw_tokens = [
            k.lower() for k in keywords if len(k) >= 4 and not k.isdigit()
        ]
        min_required_matches = 1 if len(valid_kw_tokens) <= 1 else 2

        for doc in raw_pubmed:
            searchable_text = f"{doc.title} {doc.abstract}".lower()
            match_count = sum(
                1 for tok in valid_kw_tokens if tok in searchable_text
            )
            if match_count >= min_required_matches:
                # Truncate abstract excerpt to <= 300 chars
                excerpt = (
                    doc.abstract[:297] + "..."
                    if len(doc.abstract) > 300
                    else doc.abstract
                )
                truncated_doc = PubmedDoc(
                    pmid=doc.pmid,
                    title=doc.title,
                    abstract=excerpt,
                    journal=doc.journal,
                    year=doc.year,
                    authors=doc.authors,
                    url=doc.url,
                )
                pubmed_docs.append(truncated_doc)
    else:
        pubmed_status = "no_keywords"

    # Step 4: Search MedQuAD
    medquad_col = get_medquad_collection()
    medquad_status = "ok" if medquad_col.count() > 0 else "not_indexed"
    medquad_docs = (
        search_medquad(keywords) if medquad_status == "ok" else []
    )

    return {
        "pubmed": pubmed_docs,
        "medquad": medquad_docs,
        "status": {
            "pubmed": pubmed_status,
            "medquad": medquad_status,
        },
        "removed_counts": removed_counts,
        "keywords": keywords,
    }
