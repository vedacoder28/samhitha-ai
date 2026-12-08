from typing import Any, Optional, Union
import config
from src.stats import wilson_interval


def _suppress_count(count: int, total: int) -> Union[int, str]:
    """Suppress count to '<3' if cell is small, or 'Suppressed' if complement is small."""
    if count == 0:
        return 0
    complement = total - count
    cell_safe = count >= config.CELL_MIN
    comp_safe = (complement == 0) or (complement >= config.CELL_MIN)
    if cell_safe and comp_safe:
        return count
    if count < config.CELL_MIN:
        return f"<{config.CELL_MIN}"
    return "Suppressed"


def build_peer_view(
    stats: dict[str, Any], hospital: str, query_hash: str
) -> dict[str, Any]:
    """Construct a privacy-preserving, disclosure-controlled peer view of cohort statistics."""
    n = stats.get("matching_cases", 0)

    # 1. Cohort size below sharing threshold
    if n < config.K_MIN_SHARE:
        return {
            "hospital": hospital,
            "query_hash": query_hash,
            "eligible": False,
            "matching_cases": None,
            "avg_similarity": None,
            "improved_rate": None,
            "outcome_lcb": None,
            "rate_band": None,
            "rate_rounded": None,
            "outcomes": None,
            "recovery_days": None,
            "treatments": [],
            "treatment_changes": {"count": 0, "reasons": {}},
            "headline": f"Cohort size below sharing threshold (<{config.K_MIN_SHARE} cases)",
        }

    raw_outcomes = stats.get("outcomes", {}) or {}
    improved_count = raw_outcomes.get("improved", 0)
    p = improved_count / n if n > 0 else 0.0

    # Calculate Wilson lower confidence bound
    lower_bound, _ = wilson_interval(improved_count, n, z=1.96)

    # Recovery days formatting
    rec = stats.get("recovery_days")
    median_days_str = str(round(rec["median"])) if rec and "median" in rec else "N/A"

    # Top drug info
    raw_treatments = stats.get("treatments", []) or []
    top_drug_name = "Standard Care"
    top_drug_cases = 0
    if raw_treatments:
        top_drug = raw_treatments[0]
        top_drug_name = top_drug.get("drug", "Standard Care")
        top_drug_cases = top_drug.get("cases", 0)

    if top_drug_cases >= 5:
        top_drug_cases_str = "5-9 cases"
    else:
        pub_top = _suppress_count(top_drug_cases, n)
        top_drug_cases_str = "<3 cases" if pub_top == f"<{config.CELL_MIN}" else "suppressed cases"

    # Treatment changes count
    raw_tc = stats.get("treatment_changes", {}) or {}
    changes_count = raw_tc.get("count", 0)
    changes_reasons = raw_tc.get("reasons", {}) or {}
    pub_changes_count = _suppress_count(changes_count, n)
    pub_reasons = {
        k: _suppress_count(v, changes_count) for k, v in changes_reasons.items()
    }

    # Outcomes suppression
    pub_outcomes = {
        k: _suppress_count(v, n) for k, v in raw_outcomes.items()
    }

    # Format treatment changes in headline
    if pub_changes_count == "<3":
        changes_str = f"treatment changed in <3 cases."
    elif pub_changes_count == "Suppressed":
        changes_str = f"treatment changed in suppressed cases."
    else:
        changes_str = f"treatment changed in {pub_changes_count} cases."

    # Tier 2: K_MIN_SHARE <= n < RATE_NUMERIC_MIN_N
    if n < config.RATE_NUMERIC_MIN_N:
        if p < 0.40:
            rate_band = "Low <40%"
        elif p <= 0.70:
            rate_band = "Moderate 40-70%"
        else:
            rate_band = "High >70%"

        outcome_lcb = round(lower_bound, 1)

        if n < 5:
            # Under reduced cohort minimum in DEMO mode (k < 5), publish rate bands while keeping individual counts withheld
            headline = (
                f"2-4 similar cases: {rate_band} improved; "
                f"recovery time withheld; "
                f"most used: {top_drug_name} ({top_drug_cases_str}); "
                f"{changes_str}"
            )
            return {
                "hospital": hospital,
                "query_hash": query_hash,
                "eligible": True,
                "matching_cases": "2-4",
                "avg_similarity": round(stats.get("avg_similarity", 0.8), 2),
                "improved_rate": None,
                "outcome_lcb": outcome_lcb,
                "rate_band": rate_band,
                "rate_rounded": None,
                "outcomes": pub_outcomes,
                "recovery_days": {},
                "treatments": [],
                "treatment_changes": {"count": pub_changes_count, "reasons": pub_reasons},
                "headline": headline,
            }

        matching_cases_pub: Union[int, str] = "5-9"

        # Outcomes: never publish exact integer counts for n < 10 to prevent summing to recover n
        pub_outcomes_tier2 = {k: "Suppressed" for k in raw_outcomes}

        # Treatments published with bands or cell suppression
        pub_treatments: list[dict[str, Any]] = []
        for t in raw_treatments:
            t_cases = t.get("cases", 0)
            t_imp = t.get("improved", 0)
            if t_cases < config.CELL_MIN:
                continue
            pub_t_cases: Union[int, str] = "5-9" if t_cases >= 5 else _suppress_count(t_cases, n)
            if isinstance(pub_t_cases, int):
                pub_t_cases = "Suppressed"
            pub_t_imp: Union[int, str] = _suppress_count(t_imp, t_cases)
            if isinstance(pub_t_imp, int):
                pub_t_imp = "Suppressed"
            pub_treatments.append(
                {
                    "drug": t.get("drug", "Drug"),
                    "cases": pub_t_cases,
                    "improved": pub_t_imp,
                    "rate_band": rate_band,
                    "pooled": False,
                }
            )

        if top_drug_cases >= 5:
            top_drug_cases_str = "5-9 cases"
        else:
            pub_top = _suppress_count(top_drug_cases, n)
            top_drug_cases_str = "<3 cases" if pub_top == f"<{config.CELL_MIN}" else "suppressed cases"

        pub_changes_tier2: Union[int, str] = "Suppressed" if changes_count > 0 else 0
        headline = (
            f"{matching_cases_pub} similar cases: {rate_band} improved; "
            f"recovery time withheld; "
            f"most used: {top_drug_name} ({top_drug_cases_str}); "
            f"{changes_str}"
        )

        return {
            "hospital": hospital,
            "query_hash": query_hash,
            "eligible": True,
            "matching_cases": matching_cases_pub,
            "avg_similarity": stats.get("avg_similarity"),
            "improved_rate": None,
            "outcome_lcb": outcome_lcb,
            "rate_band": rate_band,
            "rate_rounded": None,
            "outcomes": pub_outcomes_tier2,
            "recovery_days": {},  # Withheld for n < 10 to protect individual patient recovery days
            "treatments": pub_treatments,
            "treatment_changes": {
                "count": pub_changes_tier2,
                "reasons": {k: "Suppressed" for k in changes_reasons},
            },
            "headline": headline,
        }

    # Tier 3: n >= RATE_NUMERIC_MIN_N (n >= 10)
    matching_cases_pub = n
    rate_rounded = round(round(p / 0.05) * 0.05, 2)
    outcome_lcb = round(round(lower_bound / 0.05) * 0.05, 2)

    pub_treatments = []
    for t in raw_treatments:
        t_cases = t.get("cases", 0)
        t_imp = t.get("improved", 0)
        if t_cases < config.CELL_MIN:
            continue
        pub_t_cases = _suppress_count(t_cases, n)
        pub_t_imp = _suppress_count(t_imp, t_cases)
        is_numeric = isinstance(pub_t_cases, int) and isinstance(pub_t_imp, int)
        if is_numeric:
            t_rate = round(round((t_imp / t_cases) / 0.05) * 0.05, 2)
            t_lb, t_ub = wilson_interval(t_imp, t_cases, z=1.96)
            pub_treatments.append(
                {
                    "drug": t.get("drug", "Drug"),
                    "cases": pub_t_cases,
                    "improved": pub_t_imp,
                    "rate_pct": round(t_rate * 100.0, 1),
                    "ci_low_pct": round(t_lb * 100.0, 1),
                    "ci_high_pct": round(t_ub * 100.0, 1),
                    "pooled": True,
                }
            )
        else:
            pub_treatments.append(
                {
                    "drug": t.get("drug", "Drug"),
                    "cases": pub_t_cases,
                    "improved": pub_t_imp,
                    "rate_band": "Suppressed",
                    "pooled": False,
                }
            )

    pct_rounded = int(round(rate_rounded * 100))
    pub_imp_str = str(pub_outcomes.get("improved", ""))
    if pub_imp_str == "<3":
        imp_part = f"{pct_rounded}%"
    else:
        imp_part = f"{pub_imp_str} improved ({pct_rounded}%)"

    pub_top_drug_cases = _suppress_count(top_drug_cases, n)
    top_drug_cases_str = (
        f"{pub_top_drug_cases} cases"
        if isinstance(pub_top_drug_cases, int)
        else "<3 cases"
    )

    headline = (
        f"{n} similar cases: {imp_part}; "
        f"median recovery {median_days_str} days; "
        f"most used: {top_drug_name} ({top_drug_cases_str}); "
        f"{changes_str}"
    )

    return {
        "hospital": hospital,
        "query_hash": query_hash,
        "eligible": True,
        "matching_cases": matching_cases_pub,
        "avg_similarity": stats.get("avg_similarity"),
        "improved_rate": None,
        "outcome_lcb": outcome_lcb,
        "rate_band": None,
        "rate_rounded": rate_rounded,
        "outcomes": pub_outcomes,
        "recovery_days": rec,
        "treatments": pub_treatments,
        "treatment_changes": {
            "count": pub_changes_count,
            "reasons": pub_reasons,
        },
        "headline": headline,
    }
