"""Shared display helpers for counsel-facing numbers.

Keep formatting decisions here so the CLI summary and draft memo never
disagree on how a probability or dollar figure is shown.
"""
from __future__ import annotations

# Probabilities at or above this ceiling render as "> 99.9%" rather than
# "100.0%" — a Monte Carlo mass of 1.0 is almost-sure, not a mathematical
# certainty counsel should overclaim in a memo.
_PROBABILITY_NEAR_CERTAIN: float = 0.999


def format_probability_pct(p: float) -> str:
    """Format a 0..1 probability for counsel-facing display.

    Values in ``[0.999, 1.0]`` render as ``> 99.9%`` (and the symmetric
    floor ``<= 0.001`` as ``< 0.1%``) so the memo never claims ``100.0%`` /
    ``0.0%`` from floating-point MC mass.
    """
    if p >= _PROBABILITY_NEAR_CERTAIN:
        return "> 99.9%"
    if p <= 1.0 - _PROBABILITY_NEAR_CERTAIN:
        return "< 0.1%"
    return f"{p:.1%}"
