import re
from typing import Any, Optional
import numpy as np
import config
from src.node.disclosure import build_peer_view
from src.node.schemas import GroupSummary, ScrubbedQuery, validate_group_summary
from src.node.similarity import case_similarity, relevance_gate
from src.stats import rate_with_flag


def group_summary(
    cards: list[dict[str, Any]],
    query: ScrubbedQuery,
    hospital: str = "",
    requester_is_self: bool = False,
) -> dict[str, Any]:
    """Aggregate de-identified patient cards into a privacy-preserving GroupSummary."""
    hospital_name = hospital
    q_hash = query.canonical_hash()

    # Filter to only shared cards (blocked cards never aggregated)
    shared_cards = [c for c in cards if c.get("share_status") == "shared"]

    # Filter out cases with dx_concept=None (unmapped diagnoses excluded from all matching)
    valid_cards: list[dict[str, Any]] = []
    for c in shared_cards:
        dx_c = c.get("dx_concept")
        if not dx_c and c.get("primary_diagnosis"):
            from src.node.dx_vocab import normalize

            norm = normalize(c["primary_diagnosis"])
            dx_c = norm.id if norm else None
        if dx_c is not None:
            valid_cards.append(c)

    # Filter by relevance gate
    gated_cards: list[dict[str, Any]] = []
    card_sims: list[float] = []

    for c in valid_cards:
        if relevance_gate(query, c):
            sim = case_similarity(query, c)
            gated_cards.append(c)
            card_sims.append(sim)

    matching_cases = len(gated_cards)

    # If below K_MIN_SHARE and peer view, disclosure handles it
    if matching_cases < config.K_MIN_SHARE and not requester_is_self:
        peer_dict = build_peer_view(
            {"matching_cases": matching_cases}, hospital=hospital_name, query_hash=q_hash
        )
        validate_group_summary(peer_dict)
        return peer_dict

    # Sort gated cards by similarity desc
    scored_pairs = sorted(
        zip(gated_cards, card_sims), key=lambda x: x[1], reverse=True
    )
    sorted_cards = [p[0] for p in scored_pairs]
    sorted_sims = [p[1] for p in scored_pairs]

    top_sims = sorted_sims[: config.TOP_N_SIM]
    avg_similarity = round(float(np.mean(top_sims)), 4) if top_sims else 0.0

    # Outcomes count
    outcomes_counts = {
        "improved": 0,
        "stable": 0,
        "unresponsive": 0,
        "adverse": 0,
    }
    for c in sorted_cards:
        st = str(c.get("status", "")).lower()
        if "improved" in st:
            outcomes_counts["improved"] += 1
        elif "stable" in st:
            outcomes_counts["stable"] += 1
        elif "unresponsive" in st:
            outcomes_counts["unresponsive"] += 1
        elif "adverse" in st:
            outcomes_counts["adverse"] += 1

    improved_count = outcomes_counts["improved"]
    improved_rate = (
        round(improved_count / matching_cases, 4) if matching_cases > 0 else 0.0
    )

    # Recovery days stats
    recovery_vals = [
        float(c["days_to_recovery"])
        for c in sorted_cards
        if c.get("days_to_recovery") is not None
    ]
    recovery_stats: Optional[dict[str, Any]] = None
    median_days_str = "N/A"
    if recovery_vals:
        med = float(np.median(recovery_vals))
        p25 = float(np.percentile(recovery_vals, 25))
        p75 = float(np.percentile(recovery_vals, 75))
        recovery_stats = {
            "median": round(med, 1),
            "p25": round(p25, 1),
            "p75": round(p75, 1),
            "n": len(recovery_vals),
        }
        median_days_str = str(round(med))

    # Treatment effectiveness aggregation
    drug_buckets: dict[str, dict[str, int]] = {}
    for c in sorted_cards:
        raw_drugs = c.get("effective_drugs_csv") or ""
        drugs_list = [d.strip() for d in raw_drugs.split(",") if d.strip()]
        is_imp = c.get("status") in config.POSITIVE_STATUSES
        for d in drugs_list:
            clean_d = re.sub(r"\s+\d+.*", "", d).strip().title()
            if not clean_d:
                clean_d = d.strip()
            if clean_d not in drug_buckets:
                drug_buckets[clean_d] = {"cases": 0, "improved": 0}
            drug_buckets[clean_d]["cases"] += 1
            if is_imp:
                drug_buckets[clean_d]["improved"] += 1

    treatments_list: list[dict[str, Any]] = []
    top_drug_name = "Standard Care"
    top_drug_cases = 0

    for drug_name, counts in sorted(
        drug_buckets.items(), key=lambda x: x[1]["cases"], reverse=True
    ):
        n_cases = counts["cases"]
        n_imp = counts["improved"]
        flag_data = rate_with_flag(n_imp, n_cases)
        treatments_list.append(
            {
                "drug": drug_name,
                "cases": n_cases,
                "improved": n_imp,
                "rate_pct": flag_data["pct"],
                "ci_low_pct": flag_data["ci_low_pct"],
                "ci_high_pct": flag_data["ci_high_pct"],
            }
        )
        if n_cases > top_drug_cases:
            top_drug_cases = n_cases
            top_drug_name = drug_name

    # Treatment changes aggregation
    changes_count = sum(1 for c in sorted_cards if c.get("treatment_changed") == 1)
    reasons_counts: dict[str, int] = {}
    for c in sorted_cards:
        if c.get("treatment_changed") == 1 and c.get("change_reason"):
            r = str(c.get("change_reason"))
            reasons_counts[r] = reasons_counts.get(r, 0) + 1

    treatment_changes = {
        "count": changes_count,
        "reasons": reasons_counts,
    }

    # Pass through disclosure control for peer view
    if not requester_is_self:
        raw_stats = {
            "matching_cases": matching_cases,
            "avg_similarity": avg_similarity,
            "outcomes": outcomes_counts,
            "recovery_days": recovery_stats,
            "treatments": treatments_list,
            "treatment_changes": treatment_changes,
        }
        peer_dict = build_peer_view(
            raw_stats, hospital=hospital_name, query_hash=q_hash
        )
        validate_group_summary(peer_dict)
        return peer_dict

    # Local view (requester_is_self=True): keeps exact numbers and local case excerpts
    pct_imp = int(round(improved_rate * 100))
    headline = (
        f"{matching_cases} similar cases: {improved_count} improved ({pct_imp}%); "
        f"median recovery {median_days_str} days; most used: {top_drug_name} ({top_drug_cases} cases); "
        f"treatment changed in {changes_count} cases."
    )

    summary_obj = GroupSummary(
        hospital=hospital_name,
        query_hash=q_hash,
        eligible=True,
        matching_cases=matching_cases,
        avg_similarity=avg_similarity,
        improved_rate=improved_rate,
        outcomes=outcomes_counts,
        recovery_days=recovery_stats,
        treatments=treatments_list,
        treatment_changes=treatment_changes,
        headline=headline,
    )
    res_dict = summary_obj.to_dict()

    local_cases = []
    for c, s in scored_pairs[:3]:
        eff_str = c.get("effective_drugs_csv") or ""
        tx_part = f"; Regimen: {eff_str}" if eff_str else ""
        local_cases.append(
            {
                "patient_id": c.get("patient_id"),
                "headline": f"{c.get('primary_diagnosis')} ({c.get('age_bracket')}, {c.get('gender')}) - {c.get('status')}{tx_part}",
                "badges": f"{c.get('department')} | eGFR: {c.get('egfr_band')}",
                "similarity": round(s, 3),
                "effective_drugs": eff_str,
            }
        )
    res_dict["local_cases"] = local_cases

    return res_dict
