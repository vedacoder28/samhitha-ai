import re
from typing import Any, Optional
import numpy as np
import config
from src.stats import rate_with_flag


def treatment_effectiveness(
    cards: list[dict[str, Any]], diagnosis: Optional[str] = None
) -> list[dict[str, Any]]:
    """Compute therapy response rates, recovery durations, and Wilson confidence intervals."""
    filtered_cards = cards
    if diagnosis and diagnosis.strip():
        d_clean = diagnosis.strip().lower()
        filtered_cards = [
            c
            for c in cards
            if d_clean in str(c.get("primary_diagnosis", "")).lower()
        ]

    # Group by (diagnosis, drug)
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}

    for c in filtered_cards:
        c_diag = str(c.get("primary_diagnosis", "General")).strip()
        raw_drugs = c.get("effective_drugs_csv") or ""
        drugs_list = [d.strip() for d in raw_drugs.split(",") if d.strip()]
        if not drugs_list:
            drugs_list = ["Standard Care"]

        for drug in drugs_list:
            clean_drug = re.sub(r"\s+\d+.*", "", drug).strip().title()
            if not clean_drug:
                clean_drug = drug.strip()
            key = (c_diag, clean_drug)
            if key not in groups:
                groups[key] = []
            groups[key].append(c)

    results: list[dict[str, Any]] = []
    for (diag, drug), cohort in groups.items():
        n_cases = len(cohort)
        improved_cases = sum(
            1 for c in cohort if c.get("status") in config.POSITIVE_STATUSES
        )
        flagged_rate = rate_with_flag(improved_cases, n_cases)

        days_list = [
            float(c["days_to_recovery"])
            for c in cohort
            if c.get("days_to_recovery") is not None
            and float(c["days_to_recovery"]) > 0
        ]
        mean_days = (
            round(float(np.mean(days_list)), 1) if days_list else None
        )
        median_days = (
            round(float(np.median(days_list)), 1) if days_list else None
        )

        changed_count = sum(
            1 for c in cohort if c.get("treatment_changed") == 1
        )

        results.append(
            {
                "diagnosis": diag,
                "drug": drug,
                "cases": n_cases,
                "improved": improved_cases,
                "rate_pct": flagged_rate["pct"],
                "ci_low_pct": flagged_rate["ci_low_pct"],
                "ci_high_pct": flagged_rate["ci_high_pct"],
                "low_sample": flagged_rate["low_sample"],
                "mean_days": mean_days,
                "median_days": median_days,
                "n_with_days": len(days_list),
                "changed_count": changed_count,
            }
        )

    results.sort(key=lambda x: (x["diagnosis"], -x["cases"]))
    return results
