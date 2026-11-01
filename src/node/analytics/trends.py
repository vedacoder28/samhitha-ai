from typing import Any, Optional
import numpy as np
import config


def weekly_counts(
    cards: list[dict[str, Any]], diagnosis: Optional[str] = None
) -> dict[str, int]:
    """Compute chronological case counts binned by ISO calendar week."""
    filtered = cards
    if diagnosis and diagnosis.strip():
        d_clean = diagnosis.strip().lower()
        filtered = [
            c
            for c in cards
            if d_clean in str(c.get("primary_diagnosis", "")).lower()
        ]

    counts: dict[str, int] = {}
    for c in filtered:
        week = str(c.get("visit_week", "")).strip()
        if week:
            counts[week] = counts.get(week, 0) + 1

    return dict(sorted(counts.items()))


def outbreak_alerts(cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Detect statistical incidence surges exceeding moving historical baselines."""
    # Group weekly counts by primary diagnosis
    diag_weekly: dict[str, dict[str, int]] = {}
    for c in cards:
        d = str(c.get("primary_diagnosis", "General")).strip()
        w = str(c.get("visit_week", "")).strip()
        if not d or not w:
            continue
        if d not in diag_weekly:
            diag_weekly[d] = {}
        diag_weekly[d][w] = diag_weekly[d].get(w, 0) + 1

    alerts: list[dict[str, Any]] = []

    for diag, week_dict in diag_weekly.items():
        sorted_weeks = sorted(week_dict.keys())
        # Requires at least OUTBREAK_MIN_WEEKS (4) prior weeks before current week
        if len(sorted_weeks) <= config.OUTBREAK_MIN_WEEKS:
            continue

        current_week = sorted_weeks[-1]
        current_count = week_dict[current_week]

        prior_weeks = sorted_weeks[
            -1 - config.OUTBREAK_LOOKBACK_WEEKS : -1
        ]
        if len(prior_weeks) < config.OUTBREAK_MIN_WEEKS:
            continue

        prior_counts = [week_dict[w] for w in prior_weeks]
        baseline_mean = float(np.mean(prior_counts))
        baseline_std = float(np.std(prior_counts))

        # Threshold formula: mean + OUTBREAK_SIGMA * max(std, 1.0)
        threshold = baseline_mean + config.OUTBREAK_SIGMA * max(
            baseline_std, 1.0
        )

        if (
            current_count >= config.OUTBREAK_MIN_COUNT
            and current_count > threshold
        ):
            alerts.append(
                {
                    "diagnosis": diag,
                    "week": current_week,
                    "count": current_count,
                    "baseline_mean": round(baseline_mean, 1),
                    "threshold": round(threshold, 1),
                }
            )

    return alerts
