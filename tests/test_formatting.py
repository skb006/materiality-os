"""Tests for counsel-facing probability display formatting."""
from __future__ import annotations

from materiality_os.formatting import format_probability_pct


def test_near_certain_renders_as_gt_99_9() -> None:
    assert format_probability_pct(1.0) == "> 99.9%"
    assert format_probability_pct(0.999) == "> 99.9%"
    assert format_probability_pct(0.9999) == "> 99.9%"


def test_near_zero_renders_as_lt_0_1() -> None:
    assert format_probability_pct(0.0) == "< 0.1%"
    assert format_probability_pct(0.001) == "< 0.1%"


def test_mid_range_uses_one_decimal_percent() -> None:
    assert format_probability_pct(0.5) == "50.0%"
    assert format_probability_pct(0.873) == "87.3%"
