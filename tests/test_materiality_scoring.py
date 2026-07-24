"""Tests for the materiality scoring primitives."""
from __future__ import annotations

import numpy as np
import pytest
from pydantic import ValidationError

from materiality_os.materiality import (
    DEFAULT_OPS_SUPPORT_FLOOR,
    DEFAULT_QUAL_SUPPORT_FLOOR,
    DEFAULT_RUBRIC_CONFIG,
    DEFAULT_THRESHOLDS,
    QUAL_WEIGHTS,
    QUANT_WEIGHTS,
    RUBRIC_NAME,
    OpsSupportFloor,
    QualSupportFloor,
    RubricConfig,
    SEVERITY_SCORES,
    Thresholds,
    operational_support_floor,
    qualitative_support_floor,
    score_ale_vs_revenue,
    score_business_interruption_days,
    score_customer_exposure,
    score_regulatory_fine,
)


# --- SEVERITY_SCORES ------------------------------------------------------
def test_severity_scores_exact_mapping() -> None:
    assert dict(SEVERITY_SCORES) == {
        "none": 0.0,
        "low": 0.25,
        "moderate": 0.50,
        "high": 0.75,
        "severe": 1.0,
    }


def test_severity_scores_is_frozen() -> None:
    """MappingProxyType rejects assignment with TypeError."""
    with pytest.raises(TypeError):
        SEVERITY_SCORES["catastrophic"] = 2.0  # type: ignore[index]


# --- Thresholds -----------------------------------------------------------
def test_thresholds_defaults() -> None:
    # v1.2 calibrated cutpoints (see Thresholds docstring + calibration corpus).
    t = Thresholds()
    assert t.material == 0.60
    assert t.not_material == 0.50


def test_thresholds_rejects_inverted_ordering() -> None:
    with pytest.raises(ValidationError, match="not_material < material"):
        Thresholds(material=0.30, not_material=0.50)


def test_thresholds_rejects_equal_bounds() -> None:
    with pytest.raises(ValidationError):
        Thresholds(material=0.50, not_material=0.50)


def test_thresholds_is_frozen() -> None:
    t = Thresholds()
    with pytest.raises(ValidationError):
        t.material = 0.70  # type: ignore[misc]


# --- RubricConfig ---------------------------------------------------------
def test_rubric_config_defaults_sum_to_one() -> None:
    rc = RubricConfig()
    assert rc.w_q == 0.5
    assert rc.w_l == 0.5


def test_rubric_config_rejects_nonunit_sum() -> None:
    with pytest.raises(ValidationError, match="sum to 1.0"):
        RubricConfig(w_q=0.6, w_l=0.5)


def test_rubric_config_accepts_skewed_weights() -> None:
    """Any pair summing to 1.0 is valid; overrideable per matter."""
    rc = RubricConfig(w_q=0.7, w_l=0.3)
    assert rc.w_q == 0.7
    assert rc.w_l == 0.3


def test_rubric_config_is_frozen() -> None:
    rc = RubricConfig()
    with pytest.raises(ValidationError):
        rc.w_q = 0.8  # type: ignore[misc]


# --- default.py weights ---------------------------------------------------
def test_quant_weights_sum_to_one() -> None:
    assert abs(sum(QUANT_WEIGHTS.values()) - 1.0) < 1e-9


def test_qual_weights_sum_to_one() -> None:
    assert abs(sum(QUAL_WEIGHTS.values()) - 1.0) < 1e-9


def test_quant_weights_exact_values() -> None:
    """The four canonical sub-weights, in case anyone tunes them and
    forgets to update the legal-exhibit docstring in default.py."""
    assert dict(QUANT_WEIGHTS) == {
        "ale_vs_revenue": 0.37,
        "regulatory_fine_exposure": 0.25,
        "customer_count_exposed": 0.16,
        "business_interruption_days": 0.22,
    }


def test_quant_weights_is_frozen() -> None:
    with pytest.raises(TypeError):
        QUANT_WEIGHTS["new_factor"] = 0.0  # type: ignore[index]


def test_qual_weights_is_frozen() -> None:
    from materiality_os.materiality import GerdingFactor
    with pytest.raises(TypeError):
        QUAL_WEIGHTS[GerdingFactor.REPUTATION] = 0.99  # type: ignore[index]


def test_rubric_name() -> None:
    assert RUBRIC_NAME == "default.v1"


# --- Score curves: monotonicity and bounds --------------------------------
def _dense_grid(stop: float, n: int = 500) -> np.ndarray:
    return np.linspace(0.0, stop, n)


def test_score_ale_vs_revenue_monotonic_and_bounded() -> None:
    revenue = 1_000_000_000.0
    losses = _dense_grid(stop=0.5 * revenue)  # up to 50% rev
    scores = score_ale_vs_revenue(losses, revenue)
    assert np.all(scores >= 0.0) and np.all(scores <= 1.0)
    # Strictly non-decreasing on a dense grid; sort stable check
    assert np.all(np.diff(scores) >= -1e-12)


def test_score_ale_vs_revenue_clamps_negative_and_saturates() -> None:
    s_neg = score_ale_vs_revenue(np.array([-1_000_000.0]), 1_000_000_000.0)
    s_huge = score_ale_vs_revenue(np.array([10_000_000_000.0]), 1_000_000_000.0)
    assert float(s_neg[0]) == 0.0
    assert float(s_huge[0]) == 1.0


def test_score_ale_vs_revenue_rejects_nonpositive_revenue() -> None:
    with pytest.raises(ValueError, match="positive"):
        score_ale_vs_revenue(1_000.0, 0.0)


def test_score_regulatory_fine_monotonic_and_bounded() -> None:
    ni = 100_000_000.0
    fines = _dense_grid(stop=0.5 * ni)  # up to 50% NI
    scores = score_regulatory_fine(fines, ni)
    assert np.all(scores >= 0.0) and np.all(scores <= 1.0)
    assert np.all(np.diff(scores) >= -1e-12)


def test_score_regulatory_fine_negative_ni_uses_abs() -> None:
    """Loss-making issuer: scoring should match abs(NI), not blow up."""
    s_pos = score_regulatory_fine(np.array([5_000_000.0]), 100_000_000.0)
    s_neg = score_regulatory_fine(np.array([5_000_000.0]), -100_000_000.0)
    assert float(s_pos[0]) == pytest.approx(float(s_neg[0]))


def test_score_regulatory_fine_zero_ni_saturates() -> None:
    s = score_regulatory_fine(np.array([1.0]), 0.0)
    assert float(s[0]) == 1.0


def test_score_customer_exposure_monotonic_on_grid() -> None:
    total = 10_000
    scores = [score_customer_exposure(i, total) for i in range(0, total + 1, 100)]
    for prev, curr in zip(scores, scores[1:]):
        assert curr >= prev - 1e-12
    assert all(0.0 <= s <= 1.0 for s in scores)


def test_score_customer_exposure_full_exposure_saturates() -> None:
    """v1.5 soft ceiling: 100% exposure scores 0.70, not 1.0."""
    assert score_customer_exposure(10_000, 10_000) == pytest.approx(0.70)


def test_score_customer_exposure_v15_breakpoints() -> None:
    total = 10_000
    assert score_customer_exposure(50, total) == pytest.approx(0.20)  # 0.5%
    assert score_customer_exposure(100, total) == pytest.approx(0.35)  # 1%
    assert score_customer_exposure(500, total) == pytest.approx(0.48)  # 5%
    assert score_customer_exposure(2_500, total) == pytest.approx(0.60)  # 25%
    assert score_customer_exposure(5_000, total) == pytest.approx(0.65)  # 50%


def test_score_customer_exposure_zero_exposure_is_zero() -> None:
    assert score_customer_exposure(0, 10_000) == 0.0


def test_score_customer_exposure_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        score_customer_exposure(0, 0)
    with pytest.raises(ValueError):
        score_customer_exposure(-1, 100)


def test_score_business_interruption_days_breakpoints() -> None:
    """Spot-check the documented breakpoints."""
    assert score_business_interruption_days(0.0) == 0.0
    assert score_business_interruption_days(1.0) == pytest.approx(0.20)
    assert score_business_interruption_days(3.0) == pytest.approx(0.40)
    assert score_business_interruption_days(7.0) == pytest.approx(0.65)
    assert score_business_interruption_days(14.0) == pytest.approx(0.85)
    assert score_business_interruption_days(30.0) == pytest.approx(1.00)
    # Above last breakpoint saturates to 1.0
    assert score_business_interruption_days(365.0) == 1.0


def test_score_business_interruption_days_monotonic() -> None:
    days_grid = _dense_grid(stop=60.0)
    scores = [score_business_interruption_days(d) for d in days_grid]
    for prev, curr in zip(scores, scores[1:]):
        assert curr >= prev - 1e-12


def test_score_business_interruption_days_rejects_negative() -> None:
    with pytest.raises(ValueError, match="must be >= 0"):
        score_business_interruption_days(-1.0)


# --- Qualitative independent-support floor (v1.3) -------------------------
def test_qual_support_floor_defaults() -> None:
    cfg = QualSupportFloor()
    assert cfg.trigger == 0.60
    assert cfg.floor == 0.62
    # Floor must clear the default material cutpoint to be meaningful.
    assert cfg.floor >= DEFAULT_THRESHOLDS.material
    assert DEFAULT_QUAL_SUPPORT_FLOOR == cfg


def test_qual_support_floor_is_frozen() -> None:
    with pytest.raises(ValidationError):
        QualSupportFloor().floor = 0.9  # type: ignore[misc]


def test_qualitative_support_floor_activates_at_trigger() -> None:
    cfg = QualSupportFloor()
    # Below the trigger: floor inert (returns 0.0, blend governs).
    assert qualitative_support_floor(0.0, cfg) == 0.0
    assert qualitative_support_floor(0.599, cfg) == 0.0
    # At and above the trigger: returns the floor value.
    assert qualitative_support_floor(0.60, cfg) == cfg.floor
    assert qualitative_support_floor(0.85, cfg) == cfg.floor


def test_qualitative_support_floor_trigger_is_inclusive() -> None:
    # Boundary is inclusive on the trigger (>=), matching the verdict
    # boundary convention elsewhere in the rubric.
    cfg = QualSupportFloor(trigger=0.60, floor=0.62)
    assert qualitative_support_floor(0.60, cfg) == 0.62


def test_qual_support_floor_disabled_when_zero() -> None:
    # floor=0.0 makes the mechanism inert: max(blend, 0.0) == blend.
    cfg = QualSupportFloor(floor=0.0)
    assert qualitative_support_floor(0.9, cfg) == 0.0


# --- Default constants ----------------------------------------------------
def test_default_constants_match_components() -> None:
    # v1.2 calibrated cutpoints; blend stays co-equal (Gerding 2024).
    assert DEFAULT_THRESHOLDS.material == 0.60
    assert DEFAULT_THRESHOLDS.not_material == 0.50
    assert DEFAULT_RUBRIC_CONFIG.w_q == 0.5
    assert DEFAULT_RUBRIC_CONFIG.w_l == 0.5
    # v1.3 floor defaults.
    assert DEFAULT_QUAL_SUPPORT_FLOOR.trigger == 0.60
    assert DEFAULT_QUAL_SUPPORT_FLOOR.floor == 0.62
    # v1.5 ops floor defaults.
    assert DEFAULT_OPS_SUPPORT_FLOOR.soft_bi_days == 12.0
    assert DEFAULT_OPS_SUPPORT_FLOOR.soft_floor == 0.51
    assert DEFAULT_OPS_SUPPORT_FLOOR.material_bi_days == 14.0
    assert DEFAULT_OPS_SUPPORT_FLOOR.material_floor == 0.62
    assert DEFAULT_OPS_SUPPORT_FLOOR.material_floor >= DEFAULT_THRESHOLDS.material


# --- Operational independent-support floor (v1.5) -------------------------
def test_ops_support_floor_defaults() -> None:
    cfg = OpsSupportFloor()
    assert cfg.soft_floor == 0.51
    assert cfg.material_floor == 0.62
    assert DEFAULT_OPS_SUPPORT_FLOOR == cfg


def test_ops_support_floor_is_frozen() -> None:
    with pytest.raises(ValidationError):
        OpsSupportFloor().soft_floor = 0.9  # type: ignore[misc]


def test_operational_support_floor_inert_when_customers_exposed() -> None:
    assert (
        operational_support_floor(
            customers_exposed=1,
            bi_days=30.0,
            quant_subscore=0.9,
        )
        == 0.0
    )


def test_operational_support_floor_soft_and_material_bands() -> None:
    cfg = OpsSupportFloor()
    # Below soft BI gate: inert.
    assert (
        operational_support_floor(
            customers_exposed=0, bi_days=11.0, quant_subscore=0.9, cfg=cfg
        )
        == 0.0
    )
    # Soft band: BI>=12, Q below material thresholds.
    assert (
        operational_support_floor(
            customers_exposed=0, bi_days=12.0, quant_subscore=0.40, cfg=cfg
        )
        == cfg.soft_floor
    )
    # Material via BI>=14 & Q>=0.50.
    assert (
        operational_support_floor(
            customers_exposed=0, bi_days=14.0, quant_subscore=0.50, cfg=cfg
        )
        == cfg.material_floor
    )
    # Material via alt: BI>=12 & Q>=0.60.
    assert (
        operational_support_floor(
            customers_exposed=0, bi_days=12.0, quant_subscore=0.60, cfg=cfg
        )
        == cfg.material_floor
    )


def test_operational_support_floor_vectorized() -> None:
    q = np.array([0.40, 0.55, 0.65])
    out = operational_support_floor(
        customers_exposed=0, bi_days=14.0, quant_subscore=q
    )
    assert isinstance(out, np.ndarray)
    assert out.tolist() == pytest.approx([0.51, 0.62, 0.62])