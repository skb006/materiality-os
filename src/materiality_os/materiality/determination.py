"""End-to-end materiality determination with Monte Carlo propagation and
weight-sensitivity sweep.

score_materiality() consumes a MaterialityInputs and a FAIRResult, runs
the rubric per Monte Carlo iteration (using fair_result.samples as the
per-iter loss draw), and returns a Determination carrying:

  - the point-estimate MaterialityScore (composite, subscores, verdict);
  - the MC-propagation layer (verdict-probability mass, composite 90%
    band);
  - the qualitative-confidence aggregation (categorical, input-driven —
    NOT MC-derived, because bootstrap-resampling lawyer judgment is
    meaningless);
  - the weight-sensitivity sweep (±20% per sub-weight, within-group
    renormalized, so a partner sees which single weight would flip the
    verdict).
"""
from __future__ import annotations

from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from materiality_os.fair import FAIRResult, sample_pert

from .default import QUAL_WEIGHTS, QUANT_WEIGHTS, RUBRIC_NAME
from .inputs import (
    ConfidenceLabel,
    GerdingFactor,
    MaterialityInputs,
    QualitativeFactor,
)
from .scoring import (
    DEFAULT_QUAL_SUPPORT_FLOOR,
    DEFAULT_RUBRIC_CONFIG,
    DEFAULT_THRESHOLDS,
    SEVERITY_SCORES,
    QualSupportFloor,
    RubricConfig,
    Thresholds,
    qualitative_support_floor,
    score_ale_vs_revenue,
    score_business_interruption_days,
    score_customer_exposure,
    score_regulatory_fine,
)

Verdict = Literal[
    "material", "not_material", "indeterminate_pending_investigation"
]


# ---------------------------------------------------------------------------
# Structural applicability of quant sub-factors (v1.1 calibration fix #1)
# ---------------------------------------------------------------------------
def applicable_quant_weights(inputs: MaterialityInputs) -> dict[str, float]:
    """Return the quant sub-weights with structurally-inapplicable factors
    suppressed and the remainder renormalized to sum 1.0.

    A quant factor is *structurally inapplicable* when the fact pattern makes
    its input identically zero — not merely small — so that scoring it would
    blend a meaningless 0 into the subscore at full weight:

      - ``regulatory_fine_exposure`` when no fine is modeled at all, i.e. the
        ``regulatory_exposure`` PERT is identically zero (``max == 0`` forces
        ``min == most_likely == max == 0`` given the schema's ordering). This
        is counsel's documented "no current fine view" position, not a small
        fine — a small-but-nonzero fine (any ``max > 0``) stays applicable.
      - ``customer_count_exposed`` when no customer data was exposed
        (``customers_exposed == 0``) — the modal operational / supply-chain
        fact pattern (e.g. Clorox).

    ``ale_vs_revenue`` and ``business_interruption_days`` are never suppressed:
    revenue is always positive, and a zero-day interruption is a real measured
    fact (no downtime) rather than a dimension counsel declined to assess.

    v1.0 blended the structural zeros in at full weight, silently capping the
    quant subscore — for an operational incident with no PII and no fine the
    combined ``0.25 + 0.20 = 0.45`` of quant weight was pinned to 0, holding
    the quant subscore at ~0.55 no matter how severe the actual harm.
    Suppress-and-renormalize keeps the quant subscore a weighted mean over the
    factors that actually bear on the matter. See
    ``docs/CALIBRATION_v1.0_FINDINGS.md`` §"Structural problem #1".
    """
    applicable = dict(QUANT_WEIGHTS)
    if inputs.regulatory_exposure.max <= 0.0:
        applicable.pop("regulatory_fine_exposure", None)
    if inputs.incident.customers_exposed == 0:
        applicable.pop("customer_count_exposed", None)
    total = sum(applicable.values())
    # ale_vs_revenue + business_interruption_days are never dropped, so total
    # is always >= 0.55; the guard is belt-and-suspenders.
    if total <= 0.0:  # pragma: no cover - structurally unreachable
        return dict(QUANT_WEIGHTS)
    return {name: w / total for name, w in applicable.items()}


# ---------------------------------------------------------------------------
# Output Pydantic models
# ---------------------------------------------------------------------------
class MaterialityScore(BaseModel):
    """Point-estimate rubric output. Composite = w_q * quant_subscore +
    w_l * qual_subscore. The subscores are means across MC iterations
    for quant fields that vary per iter (so they are properly weighted
    across the loss distribution rather than evaluated at an arbitrary
    single point) and a single value for qual_subscore (which does not
    vary per iter — see Determination docstring on why qual is not
    MC-propagated)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    rubric_name: str
    composite: float = Field(ge=0.0, le=1.0)
    quant_subscore: float = Field(ge=0.0, le=1.0)
    qual_subscore: float = Field(ge=0.0, le=1.0)
    determination: Verdict
    thresholds: Thresholds
    rubric_config: RubricConfig
    # v1.3: True when the qualitative independent-support floor is binding,
    # i.e. the point composite equals the floor because the linear blend
    # alone fell below it. Surfaced so the memo can disclose that the
    # determination is qualitative-support-driven rather than a pure blend.
    qual_support_floor_applied: bool = False


class WeightSensitivityRow(BaseModel):
    """One row of the weight-sensitivity sweep.

    weight_name carries a 'quant:'/'qual:' prefix so a partner reading
    the sweep table can tell at a glance which subscore group the row
    perturbs. direction is the human-readable ±20% label.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    weight_name: str
    direction: str
    baseline_composite: float = Field(ge=0.0, le=1.0)
    perturbed_composite: float = Field(ge=0.0, le=1.0)
    delta_composite: float
    flips_verdict: bool
    perturbed_verdict: Verdict


class Determination(BaseModel):
    """Full determination with Monte Carlo propagation of FAIR loss
    uncertainty plus weight-sensitivity sweep.

    The p_*_mc fields reflect the fraction of MC iterations whose
    composite falls in each verdict band. composite_score_mc_p5_p95 is
    the 90% band on the composite score itself (5th–95th percentile of
    the per-iter composite distribution).

    qual_subscore_confidence is categorical and input-quality-driven,
    not MC-derived. When it is 'low', factors_driving_low_confidence
    lists the specific GerdingFactor(s) flagged 'low' in canonical
    Gerding order so the memo template can surface them without the
    partner hunting.

    weight_sensitivity_rows answers the partner's natural question
    "would the verdict change if any single weight were 20% wrong?".
    Sixteen rows: 8 sub-weights × ±20%, with within-group
    renormalization so the perturbed weights still sum to 1.0.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    score: MaterialityScore
    verdict: Verdict
    p_material_mc: float = Field(ge=0.0, le=1.0)
    p_not_material_mc: float = Field(ge=0.0, le=1.0)
    p_indeterminate_mc: float = Field(ge=0.0, le=1.0)
    composite_score_mc_p5_p95: tuple[float, float]
    # FAIR anchor snapshot — denormalized from the FAIRResult so the
    # drafter can render the memo's FAIR summary without taking the
    # FAIRResult as a separate argument (keeps build_render_context's
    # locked (inputs, determination) signature self-sufficient).
    fair_ale: float = Field(ge=0.0)
    fair_p50: float = Field(ge=0.0)
    fair_var95: float = Field(ge=0.0)
    fair_var99: float = Field(ge=0.0)
    fair_n_iterations: int = Field(gt=0)
    fair_seed: int
    qual_subscore_confidence: ConfidenceLabel
    factors_driving_low_confidence: tuple[GerdingFactor, ...] = Field(
        default_factory=tuple
    )
    weight_sensitivity_rows: tuple[WeightSensitivityRow, ...] = Field(
        default_factory=tuple
    )


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------
def _floored_composite(
    quant_per_iter: np.ndarray,
    qual_subscore_val: float,
    rubric_config: RubricConfig,
    floor_val: float,
) -> np.ndarray:
    """Per-iter composite = max(linear blend, qualitative-support floor).

    ``floor_val`` is a scalar (the qualitative subscore does not vary per
    MC iteration), so the floor clamps the per-iter loss-driven composite
    from below wherever the linear blend dips under it — see
    :class:`~materiality_os.materiality.scoring.QualSupportFloor`."""
    linear = (
        rubric_config.w_q * quant_per_iter
        + rubric_config.w_l * qual_subscore_val
    )
    if floor_val <= 0.0:
        return linear
    return np.maximum(linear, floor_val)


def score_materiality(
    inputs: MaterialityInputs,
    fair_result: FAIRResult,
    rubric_config: RubricConfig = DEFAULT_RUBRIC_CONFIG,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    qual_support_floor: QualSupportFloor = DEFAULT_QUAL_SUPPORT_FLOOR,
) -> Determination:
    """Run the default.v1 rubric, propagating FAIR loss uncertainty
    through to the per-iteration composite, and return a Determination.

    The qualitative independent-support floor (v1.3) clamps the composite
    from below when the qualitative subscore reaches the upper band — see
    :class:`~materiality_os.materiality.scoring.QualSupportFloor`. Pass
    ``QualSupportFloor(floor=0.0)`` to disable it for a matter.

    Requires fair_result.samples to be present — the MC propagation
    reads the per-iter loss array directly. Callers that have already
    invoked .drop_samples() must re-simulate.
    """
    if fair_result.samples is None:
        raise ValueError(
            "fair_result.samples is None; rerun simulate() without "
            "drop_samples() so the scorer can Monte-Carlo-propagate"
        )

    # A floor that cannot reach the material cutpoint cannot do its job and
    # would silently mislead; fail loud on that misconfiguration.
    if 0.0 < qual_support_floor.floor < thresholds.material:
        raise ValueError(
            "qual_support_floor.floor must be >= thresholds.material when "
            f"active; got floor={qual_support_floor.floor}, "
            f"material={thresholds.material}"
        )

    loss = fair_result.samples
    n = fair_result.n_iterations
    incident = inputs.incident

    # --- Per-component arrays (cached for reuse in the sensitivity sweep) ---
    quant_arrays = _build_quant_component_arrays(loss, n, inputs)
    qual_scores = _build_qual_factor_scores(inputs.qualitative.factors)

    # Structurally-inapplicable quant factors (no fine modeled, no PII
    # exposed) are suppressed and the remaining weights renormalized, rather
    # than blended in as full-weight zeros — see applicable_quant_weights.
    quant_weights = applicable_quant_weights(inputs)

    # --- Baseline composite ------------------------------------------------
    quant_per_iter = _quant_per_iter(quant_arrays, quant_weights)
    qual_subscore_val = _qual_subscore(qual_scores, QUAL_WEIGHTS)
    floor_val = qualitative_support_floor(qual_subscore_val, qual_support_floor)
    composite_per_iter = _floored_composite(
        quant_per_iter, qual_subscore_val, rubric_config, floor_val
    )
    composite = float(composite_per_iter.mean())
    verdict = _verdict_for(composite, thresholds)
    # The floor is "binding" when, at the point estimate, the linear blend
    # alone would have fallen below it. Compared at the mean so the flag
    # matches the headline composite the memo renders.
    linear_mean = float(
        (
            rubric_config.w_q * quant_per_iter
            + rubric_config.w_l * qual_subscore_val
        ).mean()
    )
    floor_applied = floor_val > linear_mean

    # --- MC verdict probabilities ------------------------------------------
    p_material_mc = float(np.mean(composite_per_iter >= thresholds.material))
    p_not_material_mc = float(
        np.mean(composite_per_iter <= thresholds.not_material)
    )
    p_indeterminate_mc = 1.0 - p_material_mc - p_not_material_mc
    # Float arithmetic can leave p_indeterminate at a tiny negative number;
    # snap to zero rather than surfacing -1e-16 in a memo.
    if -1e-12 < p_indeterminate_mc < 0.0:
        p_indeterminate_mc = 0.0

    p5, p95 = np.percentile(composite_per_iter, [5.0, 95.0])

    # --- Qualitative-confidence aggregation --------------------------------
    qual_conf, low_factors = _aggregate_qual_confidence(
        inputs.qualitative.factors
    )

    # --- Weight-sensitivity sweep ------------------------------------------
    sensitivity_rows = _weight_sensitivity_sweep(
        baseline_composite=composite,
        baseline_verdict=verdict,
        quant_arrays=quant_arrays,
        quant_weights=quant_weights,
        qual_scores=qual_scores,
        rubric_config=rubric_config,
        thresholds=thresholds,
        qual_support_floor=qual_support_floor,
    )

    quant_subscore = float(quant_per_iter.mean())

    score = MaterialityScore(
        rubric_name=RUBRIC_NAME,
        composite=composite,
        quant_subscore=quant_subscore,
        qual_subscore=qual_subscore_val,
        determination=verdict,
        thresholds=thresholds,
        rubric_config=rubric_config,
        qual_support_floor_applied=floor_applied,
    )
    return Determination(
        score=score,
        verdict=verdict,
        p_material_mc=p_material_mc,
        p_not_material_mc=p_not_material_mc,
        p_indeterminate_mc=p_indeterminate_mc,
        composite_score_mc_p5_p95=(float(p5), float(p95)),
        fair_ale=fair_result.ale,
        fair_p50=fair_result.p50,
        fair_var95=fair_result.var95,
        fair_var99=fair_result.var99,
        fair_n_iterations=fair_result.n_iterations,
        fair_seed=fair_result.seed,
        qual_subscore_confidence=qual_conf,
        factors_driving_low_confidence=low_factors,
        weight_sensitivity_rows=tuple(sensitivity_rows),
    )


# ---------------------------------------------------------------------------
# Component builders
# ---------------------------------------------------------------------------
def _build_quant_component_arrays(
    loss: np.ndarray,
    n: int,
    inputs: MaterialityInputs,
) -> dict[str, np.ndarray]:
    """Build the four per-iter quant-component arrays. Customer exposure
    and BI-days are constants per matter and broadcast to length n so the
    weighted sum has uniform array shapes; ALE-vs-revenue and regulatory
    fines vary per iter."""
    incident = inputs.incident

    # Denominator is the assessment-period revenue (default: one quarter),
    # not annual revenue — a disclosed cyber loss lands in the income-
    # statement period it impacts. See IncidentContext and findings #2.
    s_ale_rev = np.asarray(
        score_ale_vs_revenue(loss, incident.assessment_period_revenue_usd)
    )

    # Regulatory fine: MC-propagated via PERT sampling. We seed off
    # fair_result.seed + 1 to keep fines reproducible relative to the
    # FAIR run without sample-by-sample correlation. Note: we don't have
    # fair_result.seed here — caller of this helper passes the loss
    # array; we sample our own RNG. For full determinism the orchestrator
    # passes a fixed seed; here we derive one from the loss vector hash
    # so two calls with identical inputs produce identical fines.
    reg_rng = np.random.default_rng(_deterministic_seed_from_loss(loss))
    fine_samples = sample_pert(inputs.regulatory_exposure, n, reg_rng)
    s_reg = np.asarray(
        score_regulatory_fine(fine_samples, incident.net_income_usd)
    )

    s_cust = score_customer_exposure(
        incident.customers_exposed, incident.total_customer_count
    )
    s_cust_arr = np.full(n, s_cust, dtype=float)

    s_bi = score_business_interruption_days(incident.business_interruption_days)
    s_bi_arr = np.full(n, s_bi, dtype=float)

    return {
        "ale_vs_revenue": s_ale_rev,
        "regulatory_fine_exposure": s_reg,
        "customer_count_exposed": s_cust_arr,
        "business_interruption_days": s_bi_arr,
    }


def _deterministic_seed_from_loss(loss: np.ndarray) -> int:
    """Derive a uint32 seed from the FAIR loss array so the regulatory
    PERT sampling is reproducible relative to the FAIR run without
    requiring the orchestrator to pass the seed through."""
    # First, last, and length together are sufficient to fingerprint the
    # particular FAIR run for our reproducibility purposes; full hash
    # would be more thorough but is overkill.
    h = hash((float(loss[0]), float(loss[-1]), len(loss)))
    return h & 0xFFFFFFFF


def _build_qual_factor_scores(
    factors: dict[GerdingFactor, QualitativeFactor],
) -> dict[GerdingFactor, float]:
    """Map each Gerding factor to its 0..1 severity score."""
    return {k: SEVERITY_SCORES[v.severity] for k, v in factors.items()}


def _quant_per_iter(
    quant_arrays: dict[str, np.ndarray],
    weights: "dict[str, float] | MappingProxyType[str, float]",  # type: ignore[name-defined]
) -> np.ndarray:
    """Weighted sum of per-iter quant components. Assumes weights sum to 1.0
    (caller's responsibility for the sweep; default.py enforces it at import)."""
    out = np.zeros_like(next(iter(quant_arrays.values())))
    for name, w in weights.items():
        out = out + w * quant_arrays[name]
    return out


def _qual_subscore(
    qual_scores: dict[GerdingFactor, float],
    weights: "dict[GerdingFactor, float] | MappingProxyType[GerdingFactor, float]",  # type: ignore[name-defined]
) -> float:
    """Weighted sum of per-factor qual severity scores."""
    return sum(weights[f] * qual_scores[f] for f in weights)


def _verdict_for(composite: float, thresholds: Thresholds) -> Verdict:
    if composite >= thresholds.material:
        return "material"
    if composite <= thresholds.not_material:
        return "not_material"
    return "indeterminate_pending_investigation"


def _aggregate_qual_confidence(
    factors: dict[GerdingFactor, QualitativeFactor],
) -> tuple[ConfidenceLabel, tuple[GerdingFactor, ...]]:
    """Conservative aggregation: any 'low' → 'low' (worst-case dominates,
    matching how counsel describes the weakest link in a memo); all
    'high' → 'high'; otherwise → 'medium'.

    Also returns the specific factors flagged 'low' in canonical Gerding
    order (definition order on GerdingFactor) so the memo template
    renders them deterministically.
    """
    canonical_order = list(GerdingFactor)
    low_factors = tuple(
        sorted(
            (k for k, v in factors.items() if v.confidence == "low"),
            key=canonical_order.index,
        )
    )
    if low_factors:
        return "low", low_factors
    if all(v.confidence == "high" for v in factors.values()):
        return "high", ()
    return "medium", ()


# ---------------------------------------------------------------------------
# Weight-sensitivity sweep
# ---------------------------------------------------------------------------
_SENSITIVITY_PERTURBATION: float = 0.20
"""±20% perturbation applied to each sub-weight in the sweep. 20% is the
conventional first-cut elasticity check used in DCF sensitivity tables —
large enough to expose decision-pivotal weights, small enough that the
perturbed scenario remains a plausible rubric variant."""


def _renormalize(weights: dict, key, factor: float) -> dict:
    """Scale weights[key] by `factor`, then renormalize the entire
    weights dict so the sum is restored to 1.0. Preserves the
    interpretation 'what if this weight were 20% higher relative to its
    peers' rather than dropping below normalization."""
    perturbed = dict(weights)
    perturbed[key] = perturbed[key] * factor
    s = sum(perturbed.values())
    return {k: v / s for k, v in perturbed.items()}


def _weight_sensitivity_sweep(
    *,
    baseline_composite: float,
    baseline_verdict: Verdict,
    quant_arrays: dict[str, np.ndarray],
    quant_weights: dict[str, float],
    qual_scores: dict[GerdingFactor, float],
    rubric_config: RubricConfig,
    thresholds: Thresholds,
    qual_support_floor: QualSupportFloor,
) -> list[WeightSensitivityRow]:
    """Sweep each *applicable* sub-weight ±20% and report whether the
    verdict would flip. Rows = 2 × (applicable quant weights + 4 qual
    weights): the full-rubric matter yields the canonical 16 rows
    (4 quant + 4 qual)×±20%, while a matter with a structurally-suppressed
    quant factor (no fine / no PII — see applicable_quant_weights) sweeps
    only the factors that bear on it. Each row recomputes the composite
    from cached per-component arrays (no new MC run); within-group
    renormalization preserves sum-to-1.0 so the perturbed rubric stays
    interpretable. The qualitative independent-support floor is applied to
    every perturbed composite — for qual-weight rows the perturbation
    changes the qualitative subscore and hence whether the floor triggers,
    so the sweep correctly reports a flip when a perturbed qual weight
    moves the matter across the floor's trigger band."""
    rows: list[WeightSensitivityRow] = []
    base_quant_weights = dict(quant_weights)
    base_qual_weights = dict(QUAL_WEIGHTS)

    for sign_factor, direction_label in (
        (1.0 + _SENSITIVITY_PERTURBATION, f"+{int(_SENSITIVITY_PERTURBATION*100)}%"),
        (1.0 - _SENSITIVITY_PERTURBATION, f"-{int(_SENSITIVITY_PERTURBATION*100)}%"),
    ):
        for name in base_quant_weights:
            pw = _renormalize(base_quant_weights, name, sign_factor)
            quant_per_iter = _quant_per_iter(quant_arrays, pw)
            qual_subscore_val = _qual_subscore(qual_scores, base_qual_weights)
            floor_val = qualitative_support_floor(
                qual_subscore_val, qual_support_floor
            )
            composite_iter = _floored_composite(
                quant_per_iter, qual_subscore_val, rubric_config, floor_val
            )
            perturbed_composite = float(composite_iter.mean())
            perturbed_verdict = _verdict_for(perturbed_composite, thresholds)
            rows.append(
                WeightSensitivityRow(
                    weight_name=f"quant:{name}",
                    direction=direction_label,
                    baseline_composite=baseline_composite,
                    perturbed_composite=perturbed_composite,
                    delta_composite=perturbed_composite - baseline_composite,
                    flips_verdict=(perturbed_verdict != baseline_verdict),
                    perturbed_verdict=perturbed_verdict,
                )
            )

        for factor_key in QUAL_WEIGHTS:
            pw = _renormalize(base_qual_weights, factor_key, sign_factor)
            qual_subscore_val = _qual_subscore(qual_scores, pw)
            quant_per_iter = _quant_per_iter(quant_arrays, base_quant_weights)
            floor_val = qualitative_support_floor(
                qual_subscore_val, qual_support_floor
            )
            composite_iter = _floored_composite(
                quant_per_iter, qual_subscore_val, rubric_config, floor_val
            )
            perturbed_composite = float(composite_iter.mean())
            perturbed_verdict = _verdict_for(perturbed_composite, thresholds)
            rows.append(
                WeightSensitivityRow(
                    weight_name=f"qual:{factor_key.value}",
                    direction=direction_label,
                    baseline_composite=baseline_composite,
                    perturbed_composite=perturbed_composite,
                    delta_composite=perturbed_composite - baseline_composite,
                    flips_verdict=(perturbed_verdict != baseline_verdict),
                    perturbed_verdict=perturbed_verdict,
                )
            )
    return rows
