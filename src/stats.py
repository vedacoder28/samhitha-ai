import math
from typing import Any
import config


def wilson_interval(
    successes: int, n: int, z: float = 1.96
) -> tuple[float, float]:
    """Compute the Wilson score interval for a binomial proportion."""
    if n <= 0:
        return (0.0, 0.0)

    p = successes / n
    denominator = 1.0 + (z**2) / n
    center = (p + (z**2) / (2.0 * n)) / denominator
    spread = (z * math.sqrt((p * (1.0 - p) + (z**2) / (4.0 * n)) / n)) / denominator
    lower = max(0.0, center - spread)
    upper = min(1.0, center + spread)
    return (lower, upper)


def rate_with_flag(successes: int, n: int) -> dict[str, Any]:
    """Compute percentage and Wilson interval with a low sample warning flag."""
    if n <= 0:
        return {
            "n": 0,
            "successes": 0,
            "pct": 0.0,
            "ci_low_pct": 0.0,
            "ci_high_pct": 0.0,
            "low_sample": True,
        }

    lower, upper = wilson_interval(successes, n)
    pct = round((successes / n) * 100.0, 1)
    ci_low_pct = round(lower * 100.0, 1)
    ci_high_pct = round(upper * 100.0, 1)
    low_sample = n < config.LOW_SAMPLE_N

    return {
        "n": n,
        "successes": successes,
        "pct": pct,
        "ci_low_pct": ci_low_pct,
        "ci_high_pct": ci_high_pct,
        "low_sample": low_sample,
    }
