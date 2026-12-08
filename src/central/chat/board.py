"""Three-panel federated response board builder for clinical consultation chat."""

from typing import Any, Optional
import config
from src.central.public.medquad import first_two_sentences
from src.node.schemas import validate_group_summary


def _clean_peer_published(summary: dict[str, Any]) -> dict[str, Any]:
    """Extract and validate disclosure-compliant fields for a peer hospital."""
    allowed_keys = {
        "hospital",
        "query_hash",
        "eligible",
        "matching_cases",
        "avg_similarity",
        "improved_rate",
        "outcome_lcb",
        "rate_band",
        "rate_rounded",
        "outcomes",
        "recovery_days",
        "treatments",
        "treatment_changes",
        "headline",
    }
    published: dict[str, Any] = {}
    for k in allowed_keys:
        if k in summary:
            published[k] = summary[k]

    validate_group_summary(published)
    return published


def _build_local_summary_line(local_summary: dict[str, Any]) -> str:
    """Build deterministic local summary line using only published numbers."""
    cases = local_summary.get("matching_cases")
    if not cases:
        return ""
    parts = [f"{cases} similar cases"]
    improved_rate = local_summary.get("improved_rate")
    if improved_rate is not None:
        parts.append(f"{int(round(improved_rate * 100))}% improved")
    rec = local_summary.get("recovery_days")
    if isinstance(rec, dict) and rec.get("median") is not None:
        parts.append(f"median recovery {int(round(rec['median']))} days")
    return "; ".join(parts)


def _build_peer_summary_line(published: dict[str, Any]) -> str:
    """Build deterministic peer summary line using only published numbers/bands."""
    cases = published.get("matching_cases")
    if not cases:
        return ""
    parts = [f"{cases} similar cases"]
    if published.get("rate_band"):
        parts.append(f"{published['rate_band']} improved")
    elif published.get("improved_rate") is not None:
        parts.append(f"{int(round(published['improved_rate'] * 100))}% improved")
    elif published.get("rate_rounded") is not None:
        parts.append(f"{int(round(published['rate_rounded'] * 100))}% improved")

    rec = published.get("recovery_days")
    if isinstance(rec, dict) and rec.get("median") is not None:
        parts.append(f"median recovery {int(round(rec['median']))} days")
    return "; ".join(parts)


def build_board(
    local_summary: Optional[dict[str, Any]],
    peer_ranking: list[dict[str, Any]],
    peer_summaries: list[dict[str, Any]],
    pubmed_docs: list[Any],
    medquad_docs: list[Any],
    status_info: Optional[dict[str, str]] = None,
    hospital: Optional[str] = None,
) -> dict[str, Any]:
    """Construct data structure for the 3-panel consultation board (Local, Peers, Public)."""
    status_map = status_info or {}
    pubmed_status = status_map.get("pubmed", "ok")
    medquad_status = status_map.get("medquad", "ok")

    # ---------------------------------------------------------
    # Panel 1: Local Hospital
    # ---------------------------------------------------------
    local_panel: dict[str, Any] = {
        "hospital": None,
        "matching_cases": None,
        "improved_rate": None,
        "treatments": [],
        "recovery_days": None,
        "headline": "",
        "summary_line": "",
        "cases": [],
        "tag": None,
        "empty_reason": None,
    }

    if local_summary and (local_summary.get("matching_cases") or 0) > 0:
        hosp = local_summary.get("hospital", "")
        qhash = local_summary.get("query_hash", "")
        local_panel["hospital"] = hosp
        local_panel["matching_cases"] = local_summary.get("matching_cases")
        local_panel["improved_rate"] = local_summary.get("improved_rate")
        local_panel["treatments"] = local_summary.get("treatments", [])
        local_panel["recovery_days"] = local_summary.get("recovery_days")
        local_panel["headline"] = local_summary.get("headline", "")
        local_panel["summary_line"] = _build_local_summary_line(local_summary)
        local_panel["tag"] = f"[Local: {hosp} - Cohort #{qhash}]" if hosp and qhash else None

        # Max 3 local cases
        raw_cases = local_summary.get("local_cases", [])[:3]
        formatted_cases = []
        for c in raw_cases:
            pid = c.get("patient_id", "")
            formatted_cases.append({
                "patient_id": pid,
                "headline": c.get("headline", ""),
                "badges": c.get("badges", ""),
                "similarity": c.get("similarity"),
                "tag": f"[Local - Case #{pid}]",
            })
        local_panel["cases"] = formatted_cases
    else:
        hosp = (local_summary.get("hospital") if local_summary else None) or hospital
        if hosp and hosp not in config.HOSPITALS:
            raise ValueError(f"Valid hospital identifier required for board, got {hosp!r}")
        local_panel["hospital"] = hosp
        local_panel["empty_reason"] = f"No similar cases at {hosp}" if hosp else "No similar cases at local hospital"

    # ---------------------------------------------------------
    # Panel 2: Collaborating Peer Hospitals
    # ---------------------------------------------------------
    peer_entries: list[dict[str, Any]] = []

    # Map group summaries by hospital if peer_summaries provided
    summary_by_hosp = {
        s.get("hospital"): s for s in peer_summaries if isinstance(s, dict) and s.get("hospital")
    }

    # Normalize ranking items
    ranked_candidates: list[dict[str, Any]] = []
    if peer_ranking:
        for r in peer_ranking:
            hosp = r.get("hospital", "")
            g_sum = r.get("group_summary") or summary_by_hosp.get(hosp, {})
            ranked_candidates.append({
                "hospital": hosp,
                "score": r.get("score"),
                "eligible": bool(r.get("eligible")),
                "reason": r.get("reason", ""),
                "group_summary": g_sum,
            })
    else:
        for s in peer_summaries:
            hosp = s.get("hospital", "")
            ranked_candidates.append({
                "hospital": hosp,
                "score": s.get("avg_similarity"),
                "eligible": bool(s.get("eligible")),
                "reason": s.get("headline", ""),
                "group_summary": s,
            })

    # Separate eligible and ineligible
    eligible_peers = [p for p in ranked_candidates if p["eligible"]]
    ineligible_peers = [p for p in ranked_candidates if not p["eligible"]]

    # Sort eligible by score descending
    eligible_peers.sort(
        key=lambda x: (x["score"] is not None, x["score"] if x["score"] is not None else 0.0),
        reverse=True,
    )
    # Cap eligible at TOP_PEERS
    selected_eligible = eligible_peers[: config.TOP_PEERS]

    # Build eligible peer cards
    for idx, p in enumerate(selected_eligible, start=1):
        hosp = p["hospital"]
        g_sum = p["group_summary"]
        published = _clean_peer_published(g_sum)
        qhash = published.get("query_hash", "")
        peer_entries.append({
            "hospital": hosp,
            "rank": idx,
            "score": p["score"],
            "eligible": True,
            "published": published,
            "summary_line": _build_peer_summary_line(published),
            "tag": f"[Peer: {hosp} - Cohort #{qhash}]" if qhash else f"[Peer: {hosp}]",
            "empty_reason": None,
        })

    # Build ineligible peer cards
    for p in ineligible_peers:
        hosp = p["hospital"]
        g_sum = p["group_summary"]
        published = _clean_peer_published(g_sum) if g_sum else {
            "hospital": hosp,
            "query_hash": "",
            "eligible": False,
            "matching_cases": None,
            "headline": p.get("reason") or "Cohort size below sharing threshold (<5 cases)",
        }
        peer_entries.append({
            "hospital": hosp,
            "rank": None,
            "score": None,
            "eligible": False,
            "published": published,
            "summary_line": "",
            "tag": f"[Peer: {hosp}]",
            "empty_reason": p.get("reason") or "Insufficient cohort (<5 cases)",
        })

    # ---------------------------------------------------------
    # Panel 3: Public Literature
    # ---------------------------------------------------------
    pubmed_cards: list[dict[str, Any]] = []
    for doc in pubmed_docs[:3]:
        if hasattr(doc, "pmid"):
            pmid = str(doc.pmid)
            title = doc.title
            journal = getattr(doc, "journal", "") or ""
            year = str(getattr(doc, "year", "") or "")
            abstract = getattr(doc, "abstract", "") or ""
            url = getattr(doc, "url", "") or ""
        elif isinstance(doc, dict):
            pmid = str(doc.get("pmid", ""))
            title = doc.get("title", "")
            journal = doc.get("journal", "")
            year = str(doc.get("year", ""))
            abstract = doc.get("abstract") or doc.get("excerpt", "")
            url = doc.get("url", "")
        else:
            continue

        pubmed_cards.append({
            "pmid": pmid,
            "title": title,
            "journal": journal,
            "year": year,
            "excerpt": abstract[:300],
            "url": url,
            "tag": f"[PubMed - PMID {pmid}]",
        })

    medquad_cards: list[dict[str, Any]] = []
    for mq in medquad_docs[:2]:
        if hasattr(mq, "medquad_id"):
            mid = str(mq.medquad_id)
            question = mq.question
            answer = getattr(mq, "answer", "") or ""
            source_name = getattr(mq, "source_name", "NIH / NLM") or "NIH / NLM"
            url = getattr(mq, "url", "") or ""
        elif isinstance(mq, dict):
            mid = str(mq.get("id") or mq.get("medquad_id", ""))
            question = mq.get("question", "")
            answer = mq.get("answer") or mq.get("excerpt", "")
            source_name = mq.get("source_name", "NIH / NLM") or "NIH / NLM"
            url = mq.get("url", "")
        else:
            continue

        excerpt_2s = first_two_sentences(answer)
        clean_excerpt = excerpt_2s[:240] + "..." if len(excerpt_2s) > 240 else excerpt_2s

        medquad_cards.append({
            "id": mid,
            "question": question,
            "excerpt": clean_excerpt,
            "source_name": source_name,
            "url": url,
            "tag": f"[MedQuAD - {mid}]",
        })

    # Public summary line
    counts: list[str] = []
    if pubmed_cards:
        counts.append(f"{len(pubmed_cards)} article{'s' if len(pubmed_cards) != 1 else ''}")
    if medquad_cards:
        counts.append(f"{len(medquad_cards)} clinical QA")
    public_summary = "; ".join(counts)

    # Public empty reason
    public_empty_reason: Optional[str] = None
    if medquad_status == "not_indexed":
        public_empty_reason = "MedQuAD not indexed: use the sidebar button"
    elif not pubmed_cards and not medquad_cards:
        if pubmed_status == "offline":
            public_empty_reason = "PubMed offline"
        else:
            public_empty_reason = "No relevant literature"

    public_panel: dict[str, Any] = {
        "pubmed": pubmed_cards,
        "medquad": medquad_cards,
        "status": {
            "pubmed": pubmed_status,
            "medquad": medquad_status,
        },
        "summary_line": public_summary,
        "empty_reason": public_empty_reason,
    }

    return {
        "local": local_panel,
        "peers": peer_entries,
        "public": public_panel,
    }
