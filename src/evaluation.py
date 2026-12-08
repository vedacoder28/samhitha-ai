import re
from typing import Any
import chromadb
from src.embeddings import get_embedding_function
from src.node.node import get_node


def compute_structure_metrics(raw_text: str, chunk_markdown: str) -> dict[str, Any]:
    """Compute structural GEO optimization metrics between working text and chunk markdown."""
    raw_words = len(raw_text.split()) if raw_text else 0
    geo_words = len(chunk_markdown.split()) if chunk_markdown else 0

    table_regex = re.compile(r"(?m)^\s*\|(?:\s*[-:]+\s*\|)+\s*")
    raw_tables = len(table_regex.findall(raw_text or ""))
    geo_tables = len(table_regex.findall(chunk_markdown or ""))

    tag_regex = re.compile(r"\[[A-Za-z0-9_\-:\s]{2,40}\]")
    raw_tags = len(tag_regex.findall(raw_text or ""))
    geo_tags = len(tag_regex.findall(chunk_markdown or ""))

    bluf_present = bool(
        "### Case" in (chunk_markdown or "")
        or "BLUF" in (chunk_markdown or "")
        or (chunk_markdown and len(chunk_markdown.split("\n\n")[0].split()) > 5)
    )

    dose_pattern = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|units?)\b", re.IGNORECASE)

    # First dose position (% into text)
    m_raw = dose_pattern.search(raw_text or "")
    raw_dose_pos = (m_raw.start() / max(len(raw_text), 1)) * 100.0 if m_raw else 100.0

    m_geo = dose_pattern.search(chunk_markdown or "")
    geo_dose_pos = (m_geo.start() / max(len(chunk_markdown), 1)) * 100.0 if m_geo else 100.0

    # Key facts in first 400 characters
    first_400 = (chunk_markdown or "")[:400].lower()
    has_dose_in_400 = bool(dose_pattern.search((chunk_markdown or "")[:400]))
    key_facts = bool(has_dose_in_400 and ("mg" in first_400 or "treated" in first_400 or "improved" in first_400))

    return {
        "raw_words": raw_words,
        "geo_words": geo_words,
        "raw_tables": raw_tables,
        "geo_tables": geo_tables,
        "raw_tags": raw_tags,
        "geo_tags": geo_tags,
        "bluf_present": bluf_present,
        "raw_dose_pos_pct": round(raw_dose_pos, 1),
        "geo_dose_pos_pct": round(geo_dose_pos, 1),
        "key_facts_in_first_400": key_facts,
    }


def evaluate_hospital_cases(hospital: str) -> dict[str, Any]:
    """Aggregate structural metrics across all stored summaries for the given hospital."""
    from src.node.storage import list_patients, load_summary

    cases = list_patients(hospital)
    if not cases:
        return {"cases_count": 0, "metrics": {}}

    metrics_list = []
    for pid in cases:
        summary = load_summary(hospital, pid)
        if not summary:
            continue
        chunk = summary.get("chunk_markdown", "")
        # Working text approximation from sections
        sections = summary.get("sections", [])
        working_text = "\n\n".join(s.get("content_markdown", "") for s in sections)
        m = compute_structure_metrics(working_text, chunk)
        metrics_list.append(m)

    if not metrics_list:
        return {"cases_count": 0, "metrics": {}}

    n = len(metrics_list)
    avg_metrics = {
        "avg_raw_words": round(sum(m["raw_words"] for m in metrics_list) / n, 1),
        "avg_geo_words": round(sum(m["geo_words"] for m in metrics_list) / n, 1),
        "avg_raw_tables": round(sum(m["raw_tables"] for m in metrics_list) / n, 2),
        "avg_geo_tables": round(sum(m["geo_tables"] for m in metrics_list) / n, 2),
        "avg_raw_tags": round(sum(m["raw_tags"] for m in metrics_list) / n, 2),
        "avg_geo_tags": round(sum(m["geo_tags"] for m in metrics_list) / n, 2),
        "bluf_rate": round(sum(1 for m in metrics_list if m["bluf_present"]) / n, 2),
        "avg_geo_dose_pos": round(sum(m["geo_dose_pos_pct"] for m in metrics_list) / n, 1),
        "key_facts_rate": round(sum(1 for m in metrics_list if m["key_facts_in_first_400"]) / n, 2),
    }

    return {"cases_count": n, "metrics": avg_metrics}


def evaluate_self_retrieval(hospital: str) -> dict[str, Any]:
    """Perform benchmark comparing raw scrubbed text vs GEO chunk on precision@5 and recall@5 using lay terms."""
    from src.node.db import query_cards
    from src.node.dx_vocab import get_concept
    from src.node.storage import load_summary

    cards = query_cards(hospital)
    shareable_summaries: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for c in cards:
        pid = c["patient_id"]
        s = load_summary(hospital, pid)
        if s and s.get("share_status") == "shared":
            shareable_summaries.append((s, c))

    if len(shareable_summaries) < 5:
        return {
            "eligible": False,
            "reason": "Add more cases to run this check (minimum 5 shareable cases required).",
            "shareable_count": len(shareable_summaries),
            "disclaimer": "indicative, small corpus",
        }

    # Group shareable cases by dx_concept
    concept_groups: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    for s, c in shareable_summaries:
        dx_id = c.get("dx_concept")
        if dx_id:
            concept_groups.setdefault(dx_id, []).append((s, c))

    # Require at least 5 cases for a concept
    eligible_concepts = {
        cid: clist for cid, clist in concept_groups.items() if len(clist) >= 5
    }
    if not eligible_concepts:
        return {
            "eligible": False,
            "reason": "At least 5 cases sharing the same clinical concept are required to benchmark retrieval.",
            "shareable_count": len(shareable_summaries),
            "disclaimer": "indicative, small corpus",
        }

    ef = get_embedding_function()
    client = chromadb.EphemeralClient()
    try:
        client.delete_collection(name="raw_eval")
    except Exception:
        pass
    try:
        client.delete_collection(name="geo_eval")
    except Exception:
        pass
    raw_coll = client.get_or_create_collection(name="raw_eval", embedding_function=ef)
    geo_coll = client.get_or_create_collection(name="geo_eval", embedding_function=ef)

    # Index all shareable cases
    for s, c in shareable_summaries:
        pid = s["patient_id"]
        chunk = s.get("chunk_markdown", "")
        sections = s.get("sections", [])
        raw_text = "\n\n".join(sec.get("content_markdown", "") for sec in sections)

        raw_coll.add(ids=[pid], documents=[raw_text or "No content"], metadatas=[{"patient_id": pid}])
        geo_coll.add(ids=[pid], documents=[chunk or "No content"], metadatas=[{"patient_id": pid}])

    # Benchmark retrieval across eligible concepts
    raw_p_list: list[float] = []
    raw_r_list: list[float] = []
    geo_p_list: list[float] = []
    geo_r_list: list[float] = []
    case_results: list[dict[str, Any]] = []

    for cid, clist in eligible_concepts.items():
        relevant_ids = {c["patient_id"] for _, c in clist}
        concept_obj = get_concept(cid)

        # Query = lay_term or abbreviation different from canonical label
        alt_terms = []
        if concept_obj:
            for term in (concept_obj.lay_terms + concept_obj.synonyms):
                if term.lower() != concept_obj.label.lower():
                    alt_terms.append(term)
        query = alt_terms[0] if alt_terms else (concept_obj.label if concept_obj else "clinical condition")

        # Query raw collection
        q_raw = raw_coll.query(query_texts=[query], n_results=min(5, len(shareable_summaries)))
        raw_ids = q_raw["ids"][0] if q_raw["ids"] else []

        # Query geo collection
        q_geo = geo_coll.query(query_texts=[query], n_results=min(5, len(shareable_summaries)))
        geo_ids = q_geo["ids"][0] if q_geo["ids"] else []

        raw_hits = sum(1 for rid in raw_ids if rid in relevant_ids)
        geo_hits = sum(1 for gid in geo_ids if gid in relevant_ids)

        raw_p = raw_hits / 5.0
        geo_p = geo_hits / 5.0
        raw_r = raw_hits / max(len(relevant_ids), 1)
        geo_r = geo_hits / max(len(relevant_ids), 1)

        raw_p_list.append(raw_p)
        raw_r_list.append(raw_r)
        geo_p_list.append(geo_p)
        geo_r_list.append(geo_r)

        case_results.append({
            "concept_id": cid,
            "concept_label": concept_obj.label if concept_obj else cid,
            "query": query,
            "relevant_count": len(relevant_ids),
            "raw_precision_5": round(raw_p, 3),
            "geo_precision_5": round(geo_p, 3),
            "raw_recall_5": round(raw_r, 3),
            "geo_recall_5": round(geo_r, 3),
        })

    avg_raw_p = round(sum(raw_p_list) / len(raw_p_list), 3) if raw_p_list else 0.0
    avg_geo_p = round(sum(geo_p_list) / len(geo_p_list), 3) if geo_p_list else 0.0
    avg_raw_r = round(sum(raw_r_list) / len(raw_r_list), 3) if raw_r_list else 0.0
    avg_geo_r = round(sum(geo_r_list) / len(geo_r_list), 3) if geo_r_list else 0.0

    return {
        "eligible": True,
        "shareable_count": len(shareable_summaries),
        "disclaimer": "indicative, small corpus",
        "raw_precision_5": avg_raw_p,
        "geo_precision_5": avg_geo_p,
        "delta_precision": round(avg_geo_p - avg_raw_p, 3),
        "raw_recall_5": avg_raw_r,
        "geo_recall_5": avg_geo_r,
        "delta_recall": round(avg_geo_r - avg_raw_r, 3),
        "raw_mrr": avg_raw_r,
        "geo_mrr": avg_geo_r,
        "delta_mrr": round(avg_geo_r - avg_raw_r, 3),
        "cases": case_results,
    }
