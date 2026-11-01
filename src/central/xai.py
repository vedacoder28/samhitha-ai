import re
from typing import Any, Optional
import config
from src.central.ranking import PeerScore
from src.stats import wilson_interval

CITATION_PATTERN = re.compile(
    r"\[(Local|Peer|PubMed|MedQuAD)[^\]]*\]"
)


def validate_citations(text: str, allowed_set: set[str]) -> str:
    """Strip any citation tags from answer text that do not appear in the verified evidence set."""

    def _replace(match: re.Match[str]) -> str:
        tag = match.group(0)
        return tag if tag in allowed_set else ""

    cleaned = CITATION_PATTERN.sub(_replace, text)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def build_xai(
    local_summary: Optional[dict[str, Any]],
    peer_summaries: list[dict[str, Any]],
    ranking_scores: list[PeerScore],
    query: Optional[Any] = None,
) -> Optional[dict[str, Any]]:
    """Construct explainable AI (XAI) transparent cohort metrics, treatment responses, and ranking breakdowns."""
    has_local = bool(local_summary and local_summary.get("matching_cases", 0) > 0)
    eligible_peers = [p for p in peer_summaries if p.get("eligible")]

    if not has_local and not eligible_peers:
        return None

    # 1. Cohort Similarity Percentage
    available_sims = []
    if has_local and local_summary.get("avg_similarity") is not None:
        available_sims.append(float(local_summary["avg_similarity"]))
    for p in eligible_peers:
        if p.get("avg_similarity") is not None:
            available_sims.append(float(p["avg_similarity"]))

    cohort_sim_pct = (
        round((sum(available_sims) / len(available_sims)) * 100.0, 1)
        if available_sims
        else 0.0
    )

    # 2. Match Explanation (Diagnosis, Comorbidities, Age Delta)
    explain_data = None
    if query is not None:
        from src.node.node import explain_match

        if local_summary and local_summary.get("local_cases"):
            explain_data = explain_match(query, local_summary["local_cases"][0])
        else:
            q_dx = getattr(query, "dx_concept", None)
            explain_data = {
                "diagnosis": bool(q_dx),
                "comorbidities_shared": list(getattr(query, "comorbidity_concepts", [])),
                "comorbidities_missing": [],
                "age_delta": 0,
            }

    # 3. Treatment Response Rows (Federated Pooling Across Contributing Nodes)
    treatment_rows: list[str] = []
    pooled_drugs: dict[str, dict[str, Any]] = {}
    unpooled_rows: list[dict[str, Any]] = []

    # Helper to ingest treatments from a node
    def _ingest_treatment(t: dict[str, Any], hosp_name: str) -> None:
        raw_drug = t.get("drug", "Therapy")
        clean_drug = re.sub(r"\s+\d+.*", "", raw_drug).strip().title()
        if not clean_drug:
            clean_drug = raw_drug.strip()
        cases = t.get("cases")
        imp = t.get("improved")

        # Pool only numerically published cells (both cases and improved are int)
        if isinstance(cases, int) and isinstance(imp, int):
            if clean_drug not in pooled_drugs:
                pooled_drugs[clean_drug] = {
                    "cases": 0,
                    "improved": 0,
                    "contributing_nodes": set(),
                }
            pooled_drugs[clean_drug]["cases"] += cases
            pooled_drugs[clean_drug]["improved"] += imp
            pooled_drugs[clean_drug]["contributing_nodes"].add(hosp_name)
        else:
            unpooled_rows.append(
                {
                    "hospital": hosp_name,
                    "drug": clean_drug,
                    "cases": cases,
                    "improved": imp,
                    "band": t.get("rate_band", "Suppressed"),
                }
            )

    if has_local and local_summary and local_summary.get("treatments"):
        loc_name = local_summary.get("hospital", "Local Hospital")
        for tr in local_summary["treatments"]:
            _ingest_treatment(tr, loc_name)

    for p in eligible_peers:
        p_name = p.get("hospital", "Peer")
        for tr in p.get("treatments", []):
            _ingest_treatment(tr, p_name)

    # Format pooled rows
    for drug_name, p_data in sorted(
        pooled_drugs.items(), key=lambda x: x[1]["cases"], reverse=True
    ):
        p_cases = p_data["cases"]
        p_imp = p_data["improved"]
        n_hosp = len(p_data["contributing_nodes"])
        hosp_suffix = "s" if n_hosp != 1 else ""
        hosp_phrase = f"{n_hosp} hospital{hosp_suffix}"
        lb, ub = wilson_interval(p_imp, p_cases, z=1.96)
        pct = round((p_imp / p_cases) * 100.0, 1) if p_cases > 0 else 0.0
        ci_l = round(lb * 100.0, 1)
        ci_h = round(ub * 100.0, 1)
        low_sample = p_cases < config.LOW_SAMPLE_N

        msg = (
            f"In {p_cases} similar cohort cases across {hosp_phrase}: "
            f"{round(pct)}% responded to {drug_name} (95% CI {round(ci_l)}-{round(ci_h)}%)"
        )
        if low_sample:
            msg += " ⚠️ (low sample, interpret with caution)"
        treatment_rows.append(msg)

    # Format unpooled rows
    for up in unpooled_rows:
        msg = f"{up['hospital']}: {up['drug']} ({up['cases']} cases) - not pooled (suppressed / band rate)"
        treatment_rows.append(msg)

    # 4. Recovery Summary
    recovery_notes: list[str] = []
    if has_local and local_summary and local_summary.get("recovery_days"):
        rd = local_summary["recovery_days"]
        recovery_notes.append(
            f"Local Cohort: Median recovery {rd.get('median')} days (IQR: {rd.get('p25')}-{rd.get('p75')} days, n={rd.get('n')})"
        )
    for p in eligible_peers:
        if p.get("recovery_days"):
            rd = p["recovery_days"]
            recovery_notes.append(
                f"{p.get('hospital', 'Peer')}: Median recovery {rd.get('median')} days (n={rd.get('n')})"
            )

    # 5. Treatment Changes Breakdown
    changes_notes: list[str] = []
    if has_local and local_summary and local_summary.get("treatment_changes"):
        tc = local_summary["treatment_changes"]
        changes_notes.append(f"Local modifications: {tc.get('count', 0)} cases")
    for p in eligible_peers:
        if p.get("treatment_changes"):
            tc = p["treatment_changes"]
            changes_notes.append(
                f"{p.get('hospital', 'Peer')}: {tc.get('count', '<3')} cases changed"
            )

    # 6. Peer Ranking Table
    ranking_table: list[dict[str, Any]] = []
    for r in ranking_scores:
        ranking_table.append(
            {
                "hospital": r.hospital,
                "similarity": (
                    f"{round(r.cohort_similarity * 100, 1)}%"
                    if r.cohort_similarity is not None
                    else "--"
                ),
                "improved_rate": (
                    f"{round(r.positive_outcome_rate * 100, 1)}%"
                    if r.positive_outcome_rate is not None
                    else "--"
                ),
                "volume": (
                    f"{r.matching_cases} cases"
                    if r.matching_cases is not None
                    else "<5 cases"
                ),
                "score": round(r.score, 3) if r.score is not None else "--",
                "status": "Selected" if r.eligible and r.score is not None else r.reason,
            }
        )

    return {
        "cohort_similarity_pct": cohort_sim_pct,
        "explain_match": explain_data,
        "treatment_response": treatment_rows,
        "recovery_summary": recovery_notes,
        "treatment_changes": changes_notes,
        "peer_ranking": ranking_table,
    }
