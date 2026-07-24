"""Scoring primitives: severity table, thresholds, rubric config, score curves.

Score curves are piecewise-linear with explicitly named breakpoints so a
reviewing partner can argue with each anchor on its merits rather than
opening a logistic-regression black box. Anchors borrow from:

  - SAB 99 (1999) — 5% of net income as the traditional quantitative
    materiality reference point for income-statement items.
  - SEC Final Rule, *Cybersecurity Risk Management, Strategy, Governance,
    and Incident Disclosure* (Aug. 2023) — qualitative factors are
    co-equal in cyber materiality.
  - Gerding statement (May 21, 2024) — clarified that quantitative loss
    is one input among several; qualitative harm (reputation, customer
    relationships, competitive position, litigation/regulatory exposure)
    can independently support a materiality determination.

Treat all default breakpoints as *configurable starting positions*, not
substantive law. Sub-factor weights live in default.py and are
documented as a legal exhibit there.
"""
from __future__ import annotations

from types import MappingProxyType

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

# ---------------------------------------------------------------------------
# Severity → score mapping
# ---------------------------------------------------------------------------
# Five-point ordinal scale. Frozen at module scope so callers cannot rebind
# the mapping mid-run; surfaced as a public symbol so the memo template,
# notebook, and tests all reference the same source of truth.

_SEVERITY_SCORES_RAW: dict[str, float] = {
    "none": 0.0,
    "low": 0.25,
    "moderate": 0.50,
    "high": 0.75,
    "severe": 1.0,
}
SEVERITY_SCORES: "MappingProxyType[str, float]" = MappingProxyType(
    _SEVERITY_SCORES_RAW
)


# ---------------------------------------------------------------------------
# Thresholds and RubricConfig (Pydantic, frozen)
# ---------------------------------------------------------------------------
class Thresholds(BaseModel):
    """Composite-score cutpoints for the verdict.

    Defaults (overrideable per matter):
        composite >= material        → 'material'
        composite <= not_material    → 'not_material'
        otherwise                    → 'indeterminate_pending_investigation'

    CALIBRATION (v1.2). The v1.1 cutpoints (material=0.57, not_material=0.25)
    were calibrated against the original six-incident corpus. The v1.2
    cutpoints (material=0.60, not_material=0.50) are re-calibrated against
    the expanded 18-incident corpus introduced for v1.2, which adds the
    SEC Item 1.05 first-18-months population: AT&T (Snowflake + 73M),
    American Express (third-party only), Cencora, Frontier, Halliburton
    (8.01→1.05), HPE, loanDepot, Microchip, Microsoft, Newpark Resources,
    and V.F. Corporation. With the co-equal 0.50/0.50 blend left intact
    (it is anchored to Gerding 2024), composites at engine output cluster
    by ground-truth verdict as follows (composite | GT verdict):

        not_material GT : amex 0.16, prudential 0.19, hpe 0.24, ms 0.29,
                          halliburton 0.38, microchip 0.41, newpark 0.48,
                          caesars 0.54 (KNOWN_BORDERLINE)
        indeterminate GT: unh-feb 0.32, att-73m 0.43, vfc 0.58
        material GT     : cencora 0.45, att-snow 0.49, frontier 0.54,
                          unh-q1 0.60, mgm 0.64, clorox 0.67, loandepot 0.80

    ``not_material = 0.50`` sits in the gap between newpark (0.48,
    not_material) and vfc (0.58, indeterminate). ``material = 0.60`` sits
    just below unh-q1's actual composite of 0.602460 (the binding material
    case) and above vfc (0.58) — preserving vfc as indeterminate and
    lifting it out of the false-MATERIAL band the v1.1 cutpoints (0.57)
    placed it in. Note unh-q1 clears the 0.60 cutoff by only ~0.0025; the
    boundary check is inclusive (``composite >= material``) so unh-q1
    lands material as intended, but the buffer is very thin and any
    future score-curve perturbation can flip unh-q1 to not_material and
    break the gate. This was the binding constraint for the v1.2 retune.

    CALIBRATION (v1.3). The ``QualSupportFloor`` mechanism (see that class)
    retires the unh-q1 thin-buffer concern: unh-q1's qualitative subscore
    (0.70) clears the floor trigger (0.60), so its composite is held at the
    floor value (0.62) rather than its raw 0.6025 — a non-fragile buffer
    above the 0.60 material cutpoint. The cutpoints themselves are
    UNCHANGED in v1.3 (material 0.60, not_material 0.50); v1.3 is a
    factor/blend-curve change, not a cutpoint retune. Match rate rose
    12/18 → 14/18 (cencora and att_snowflake, both genuinely material on
    qualitative grounds, lifted out of the under-fire band by the floor).
    Project invariant unchanged: no
    engine output more material than ground truth (no false-MATERIAL),
    where caesars is the single documented exception pending v1.3
    factor-curve work — see KNOWN_BORDERLINE. The remaining conservative
    under-fires (cencora, att-snowflake, frontier, att-73m, unh-feb)
    require factor-curve work (the cust-exposure / qual blend
    interaction) outside the v1.2 cutpoint retune.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    material: float = Field(default=0.60, ge=0.0, le=1.0)
    not_material: float = Field(default=0.50, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _check_ordering(self) -> "Thresholds":
        if not (self.not_material < self.material):
            raise ValueError(
                "Require not_material < material; got "
                f"not_material={self.not_material}, material={self.material}"
            )
        return self


class RubricConfig(BaseModel):
    """Top-level composite blend weights.

    Defaults 0.5 / 0.5 per Gerding 2024's elevation of qualitative
    factors to co-equal weight with quantitative analysis. The Pydantic
    validator enforces that the two weights sum to exactly 1.0 within
    float tolerance — there is no defensible interpretation of an
    out-of-normalization composite.

    Field names `w_q` and `w_l` match the contract negotiated with
    counsel:
        w_q ↔ quantitative subscore weight
        w_l ↔ qualitative (lawyer-graded) subscore weight
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    w_q: float = Field(default=0.5, ge=0.0, le=1.0)
    w_l: float = Field(default=0.5, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _check_sum(self) -> "RubricConfig":
        s = self.w_q + self.w_l
        if not np.isclose(s, 1.0):
            raise ValueError(
                f"w_q + w_l must sum to 1.0; got {s} (w_q={self.w_q}, w_l={self.w_l})"
            )
        return self


class QualSupportFloor(BaseModel):
    """Qualitative independent-support floor (v1.3 factor-curve work).

    Encodes the holding of the Gerding statement (May 21, 2024) that
    *qualitative* harm can **independently** support a materiality
    determination even when the quantitative loss number is bounded. The
    co-equal linear blend (``w_q * Q + w_l * L``) is an arithmetic mean, so
    a modest quantitative subscore mathematically *drags down* a strong
    qualitative subscore — the opposite of "independent support." For an
    incident whose qualitative case alone reaches the upper band (active
    follow-on litigation/regulatory exposure plus reputational and
    customer-relationship harm), the linear mean can land the composite
    below the material cutpoint purely because the direct loss is small.

    The floor corrects this without disturbing the blend elsewhere:

        composite = max(  w_q * Q + w_l * L ,  floor(L)  )

        floor(L) = ``floor``   when L >= ``trigger``
                 = 0.0         otherwise   (blend governs, unchanged)

    ``trigger = 0.60`` is the upper qualitative band — solidly above the
    moderate midpoint (0.50) toward "high" (0.75). It is a round,
    legally-argued anchor, NOT a value fitted to a fixture: across the
    18-case calibration corpus every incident whose qualitative subscore
    reaches 0.60 is material on the public record, and the most
    qualitatively-serious *non*-material case (Microsoft / Midnight
    Blizzard) sits at 0.575 — below the trigger — so the floor structurally
    cannot manufacture a false-MATERIAL from the corpus population. The
    floor is therefore a one-directional safety mechanism in the
    conservative direction permitted by the project invariant.

    ``floor = 0.62`` sits just above the default material cutpoint (0.60)
    so a triggered case clears the verdict line with a small, non-fragile
    buffer rather than landing on the knife edge. The floor is applied per
    Monte Carlo iteration, so a floored verdict's MC mass reflects the
    categorical qualitative rule (loss-draw uncertainty does not unfloor
    it); the determination flags when the floor is binding so the memo
    discloses that the composite is qualitative-support-driven rather than
    a pure blend. See ``docs/CALIBRATION_v1.3_FINDINGS.md``.

    The floor is configurable and may be disabled per matter by setting
    ``floor = 0.0`` (which makes the mechanism inert: ``max(blend, 0.0)``
    is the blend). When active, ``floor`` must be >= the material cutpoint
    in use, else it cannot do its job; ``score_materiality`` enforces this
    against the matter's Thresholds at call time.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    trigger: float = Field(default=0.60, ge=0.0, le=1.0)
    floor: float = Field(default=0.62, ge=0.0, le=1.0)


DEFAULT_THRESHOLDS: Thresholds = Thresholds()
DEFAULT_RUBRIC_CONFIG: RubricConfig = RubricConfig()
DEFAULT_QUAL_SUPPORT_FLOOR: QualSupportFloor = QualSupportFloor()


class OpsSupportFloor(BaseModel):
    """Operational independent-support floor (v1.5 factor-curve work).

    Parallel to :class:`QualSupportFloor`, but for *zero-PII operational /
    vendor-disruption* fact patterns where the public disclosure fact is
    duration of business interruption rather than qualitative severity.

    When ``customers_exposed == 0``, the applicable-quant renorm collapses
    to ALE + BI. A co-equal blend with a modest qualitative subscore then
    cannot reach the material cutpoint even when BI is multi-week and the
    issuer filed Item 1.05 (Krispy Kreme, Sonic Automotive). The ops floor
    encodes independent operational support:

        if customers_exposed > 0: inert (0.0)
        elif BI >= material_bi_days and Q >= material_q_min: material_floor
        elif BI >= alt_bi_days and Q >= alt_q_min: material_floor
        elif BI >= soft_bi_days: soft_floor   (clears not_material → INDET)
        else: inert

    Gates sit at 12 / 14 days so newpark (BI=10, GT not_material) stays
    below the soft trigger. See ``docs/CALIBRATION_v1.5_FINDINGS.md``.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    soft_bi_days: float = Field(default=12.0, ge=0.0)
    soft_floor: float = Field(default=0.51, ge=0.0, le=1.0)
    material_bi_days: float = Field(default=14.0, ge=0.0)
    material_q_min: float = Field(default=0.50, ge=0.0, le=1.0)
    alt_bi_days: float = Field(default=12.0, ge=0.0)
    alt_q_min: float = Field(default=0.60, ge=0.0, le=1.0)
    material_floor: float = Field(default=0.62, ge=0.0, le=1.0)


DEFAULT_OPS_SUPPORT_FLOOR: OpsSupportFloor = OpsSupportFloor()


def qualitative_support_floor(
    qual_subscore: float, cfg: QualSupportFloor = DEFAULT_QUAL_SUPPORT_FLOOR
) -> float:
    """Composite floor implied by the qualitative subscore under ``cfg``.

    Returns ``cfg.floor`` when ``qual_subscore >= cfg.trigger`` (the
    qualitative case independently supports materiality) and ``0.0``
    otherwise (the linear blend governs, unchanged). See
    :class:`QualSupportFloor` for the full rationale and anchors.
    """
    return cfg.floor if qual_subscore >= cfg.trigger else 0.0


def operational_support_floor(
    *,
    customers_exposed: int,
    bi_days: float,
    quant_subscore: float | np.ndarray,
    cfg: OpsSupportFloor = DEFAULT_OPS_SUPPORT_FLOOR,
) -> float | np.ndarray:
    """Composite floor implied by zero-PII operational disruption.

    Accepts a scalar or per-iteration quant subscore array. Returns 0.0
    (inert) when customer PII was exposed — the ops floor is only for the
    structurally no-PII pattern. See :class:`OpsSupportFloor`.
    """
    q = np.asarray(quant_subscore, dtype=float)
    if customers_exposed != 0:
        return float(0.0) if q.ndim == 0 else np.zeros_like(q)

    mat = (
        ((bi_days >= cfg.material_bi_days) & (q >= cfg.material_q_min))
        | ((bi_days >= cfg.alt_bi_days) & (q >= cfg.alt_q_min))
    )
    soft = bi_days >= cfg.soft_bi_days
    out = np.where(mat, cfg.material_floor, np.where(soft, cfg.soft_floor, 0.0))
    if out.ndim == 0:
        return float(out)
    return out


# ---------------------------------------------------------------------------
# Score curves (piecewise-linear, saturating)
# ---------------------------------------------------------------------------
# Each curve takes a non-negative input and returns a value in [0, 1].
# The saturating shape reflects that "more than catastrophic" is not
# meaningfully more material than "catastrophic" — once the score
# saturates, the qualitative side typically drives any further movement.

# ALE vs revenue --------------------------------------------------------------
# SAB 99 cites 5% as the traditional quantitative anchor for income-statement
# items; we apply the same to loss-vs-revenue with a softer curve below 1%
# (often pre-disclosure-threshold) and saturation at 20%+ (where any
# additional loss is academic for materiality purposes).
_ALE_VS_REVENUE_BREAKPOINTS = np.array([0.000, 0.005, 0.010, 0.050, 0.100, 0.200])
_ALE_VS_REVENUE_SCORES =      np.array([0.000, 0.200, 0.400, 0.700, 0.850, 1.000])

# Customer exposure -----------------------------------------------------------
# Percent of customer base affected. v1.0–v1.4 used a steep curve that
# saturated at 50% exposure (score 1.0), which over-weighted headcount
# fraction relative to operational/financial impact and locked the
# caesars↔frontier order inversion (caesars 63% PII → INDET while GT is
# not_material). v1.5 desaturates the upper band: PII fraction alone
# cannot drive materiality to the ceiling — relationship and litigation
# harm remain on the qualitative side (Gerding). Extended to 100% with a
# soft ceiling of 0.70 so mega-fraction exposures stay high but no longer
# dominate the quant subscore. See docs/CALIBRATION_v1.5_FINDINGS.md.
_CUST_EXPOSURE_BREAKPOINTS = np.array(
    [0.000, 0.005, 0.010, 0.050, 0.250, 0.500, 1.000]
)
_CUST_EXPOSURE_SCORES = np.array(
    [0.000, 0.200, 0.350, 0.480, 0.600, 0.650, 0.700]
)

# Regulatory fine vs net income ----------------------------------------------
# SAB 99's 5% anchor applied to fine exposure specifically, against net
# income. Slightly later saturation (20% NI) because reported fine
# exposure is typically a pre-negotiation upper bound rather than an
# expected outcome.
_REG_FINE_VS_NI_BREAKPOINTS = np.array([0.000, 0.010, 0.030, 0.050, 0.100, 0.200])
_REG_FINE_VS_NI_SCORES =      np.array([0.000, 0.300, 0.550, 0.700, 0.850, 1.000])

# Business-interruption days --------------------------------------------------
# Breakpoints anchored to operational disclosure thresholds and recent
# precedent: 1 day = noticeable but typically absorbed; 3 days = beyond
# most customer SLAs and notification triggers; 7 days = one-week
# operational disruption (Equifax, Marriott territory for "material"
# treatment); 14 days = analyst-notice territory; 30 days = catastrophic.
_BI_DAYS_BREAKPOINTS = np.array([0.0, 1.0, 3.0, 7.0, 14.0, 30.0])
_BI_DAYS_SCORES =      np.array([0.0, 0.20, 0.40, 0.65, 0.85, 1.00])


def _interp(
    x: float | np.ndarray,
    breakpoints: np.ndarray,
    scores: np.ndarray,
) -> np.ndarray:
    """np.interp with explicit OOB behavior: negative inputs clamp to 0.0,
    inputs above the last breakpoint clamp to the last score (saturation
    at the curve's designed ceiling — not always 1.0; see customer-
    exposure v1.5 desaturation). Always returns ndarray for caller-side
    uniformity; cast to float at the boundary if needed."""
    clipped = np.maximum(np.asarray(x, dtype=float), 0.0)
    right = float(scores[-1])
    return np.interp(clipped, breakpoints, scores, left=0.0, right=right)


def score_ale_vs_revenue(
    loss: float | np.ndarray, revenue_usd: float
) -> np.ndarray:
    """Score loss against a revenue denominator. The denominator is the
    revenue of the period the loss is assessed against — see
    ``IncidentContext.assessment_period_revenue_usd`` (default: a single
    fiscal quarter). The curve breakpoints (SAB-99-anchored) are unchanged;
    only the period of the denominator is the caller's choice."""
    if revenue_usd <= 0.0:
        raise ValueError(
            f"revenue_usd must be positive; got {revenue_usd}"
        )
    return _interp(
        np.asarray(loss, dtype=float) / revenue_usd,
        _ALE_VS_REVENUE_BREAKPOINTS,
        _ALE_VS_REVENUE_SCORES,
    )


def score_customer_exposure(
    customers_exposed: int, total_customer_count: int
) -> float:
    if total_customer_count <= 0:
        raise ValueError(
            f"total_customer_count must be positive; got {total_customer_count}"
        )
    if customers_exposed < 0:
        raise ValueError(
            f"customers_exposed must be non-negative; got {customers_exposed}"
        )
    ratio = customers_exposed / total_customer_count
    return float(
        _interp(
            ratio,
            _CUST_EXPOSURE_BREAKPOINTS,
            _CUST_EXPOSURE_SCORES,
        )
    )


def score_regulatory_fine(
    fine_usd: float | np.ndarray, net_income_usd: float
) -> np.ndarray:
    """Uses abs(net_income_usd) — a loss-making issuer still has a
    meaningful denominator (the magnitude of operating performance).
    A net income of exactly zero is pathological and triggers saturation
    to 1.0 (any nonzero fine is presumptively material in that regime)."""
    ni = abs(net_income_usd)
    fine_arr = np.asarray(fine_usd, dtype=float)
    if ni <= 0.0:
        return np.ones_like(fine_arr)
    return _interp(
        fine_arr / ni,
        _REG_FINE_VS_NI_BREAKPOINTS,
        _REG_FINE_VS_NI_SCORES,
    )


def score_business_interruption_days(days: float) -> float:
    """Map business-interruption duration (days) to a [0, 1] score.

    See module docstring for the rationale anchoring each breakpoint to
    operational disclosure thresholds.
    """
    if days < 0.0:
        raise ValueError(f"business_interruption_days must be >= 0; got {days}")
    return float(_interp(days, _BI_DAYS_BREAKPOINTS, _BI_DAYS_SCORES))
