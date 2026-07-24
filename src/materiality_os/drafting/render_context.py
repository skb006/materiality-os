"""RenderContext + build_render_context — the load-bearing legal-translation layer.

The Pydantic models upstream (MaterialityInputs, Determination) speak
the engine's language: floats, enums, MC outputs. The Jinja2 templates
downstream speak the memo's language: bold dollar strings, plain-English
verdict phrases, boolean flags for conditional blocks.
build_render_context() translates.

Templates MUST read flat fields like ``{{ ale_rounded }}`` and
``{% if investigation_ongoing %}``. If a template needs to traverse a
nested object, that's a bug in THIS module, not the template. Adding a
field here is the standard way to surface a new datum to templates.
"""
from __future__ import annotations

from datetime import date
from types import MappingProxyType

from pydantic import BaseModel, ConfigDict, Field

from materiality_os.materiality import (
    Determination,
    GerdingFactor,
    MaterialityInputs,
    QUAL_WEIGHTS,
    SEVERITY_SCORES,
    score_ale_vs_revenue,
    score_business_interruption_days,
    score_customer_exposure,
    score_regulatory_fine,
)
from materiality_os.materiality.determination import applicable_quant_weights
from materiality_os.formatting import format_probability_pct

from .placeholders import (
    ATTORNEY_REVIEW,
    FACT_NOT_YET_ESTABLISHED,
    TO_BE_CONFIRMED,
    render_placeholder,
)


# ---------------------------------------------------------------------------
# VERDICT_PHRASES — legal exhibit
# ---------------------------------------------------------------------------
"""Treat this dict as a legal exhibit. Phrasing rationale:

- ``material``: Direct statement of materiality determination and the
  resulting Item 1.05 obligation. Anchors the determination to
  ``Based on the analysis below`` so the phrase is rooted in
  documented reasoning rather than bare assertion.

- ``not_material``: Mirrors the material phrasing for parallel structure.
  Uses ``the standards applicable to Item 1.05`` rather than ``Item 1.05``
  alone to acknowledge that the conclusion turns on the materiality
  standard, not the existence of an obligation.

- ``indeterminate_pending_investigation``: Open determination pending
  continued investigation. References the date hereof so the memo is
  unambiguous about its temporal scope, and reserves counsel's right to
  revise without committing to a specific resolution timeline (which
  would itself be a representation).
"""
_VERDICT_PHRASES_RAW: dict[str, str] = {
    "material": (
        "Based on the analysis below, counsel has determined that the "
        "Incident is material to the Company and that disclosure under "
        "Item 1.05 of Form 8-K is required."
    ),
    "not_material": (
        "Based on the analysis below, counsel has determined that the "
        "Incident is not material to the Company under the standards "
        "applicable to Item 1.05 of Form 8-K."
    ),
    "indeterminate_pending_investigation": (
        "Counsel's materiality determination is pending continued "
        "investigation; the factual record has not yet developed "
        "sufficiently to support a final determination under Item 1.05 "
        "of Form 8-K, and counsel reserves the right to revise the "
        "determination upon receipt of additional facts."
    ),
}
VERDICT_PHRASES: "MappingProxyType[str, str]" = MappingProxyType(
    _VERDICT_PHRASES_RAW
)


# ---------------------------------------------------------------------------
# Per-factor table row (template-flat)
# ---------------------------------------------------------------------------
class FactorRow(BaseModel):
    """One row of the per-factor reasoning table. Flat by construction;
    the template iterates and reads fields directly."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    label: str
    kind: str  # "Quantitative" | "Qualitative"
    score_str: str  # "0.78"
    weight_str: str  # "0.40"
    contribution_str: str  # "0.312"
    confidence: str  # "Medium" / "High" / "Low" / "—" (for quant)
    reasoning: str  # evidence_notes for qual; derived blurb for quant


# ---------------------------------------------------------------------------
# RenderContext (the flat, frozen translation layer)
# ---------------------------------------------------------------------------
class RenderContext(BaseModel):
    """Flat, frozen, template-facing render context.

    Built only via build_render_context(). Templates read its fields
    directly, never nested objects. Adding a field here is the way to
    surface a new datum to templates; adding logic to a template is a
    code smell.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    # --- Identity / dates ---
    incident_id: str
    incident_date_iso: str
    incident_date_long: str
    render_date_iso: str
    render_date_long: str
    rubric_name: str

    # --- Issuer ---
    entity_name: str
    ticker: str

    # --- Incident facts (rendered) ---
    incident_summary: str
    incident_disclosure_block: str  # 8-K body text (user-provided OR fallback w/ TBC)
    annual_revenue_exact: str
    annual_revenue_rounded: str
    net_income_exact: str
    net_income_rounded: str
    total_customer_count_str: str
    customers_exposed_str: str
    customer_exposure_pct: str
    business_interruption_str: str

    # --- Memo header ---
    # Deferred to pause gate; current default: placeholder for all three.
    memo_to: str
    memo_from: str
    memo_re: str

    # --- Determination headline ---
    verdict: str
    verdict_phrase: str
    composite_str: str
    quant_subscore_str: str
    qual_subscore_str: str
    threshold_material_str: str
    threshold_not_material_str: str
    rubric_w_q_str: str
    rubric_w_l_str: str

    # --- MC propagation ---
    p_material_pct: str
    p_not_material_pct: str
    p_indeterminate_pct: str
    composite_p5_str: str
    composite_p95_str: str

    # --- FAIR anchor (denormalized from Determination) ---
    ale_exact: str
    ale_rounded: str
    p50_exact: str
    p50_rounded: str
    var95_exact: str
    var95_rounded: str
    var99_exact: str
    var99_rounded: str
    n_iterations_str: str
    fair_seed: int

    # --- Qualitative ---
    qual_subscore_confidence: str  # raw lowercase ('low'/'medium'/'high'); template applies | capitalize
    qual_confidence_low: bool
    factors_driving_low_confidence: tuple[str, ...]
    per_factor_rows: tuple[FactorRow, ...]

    # --- Conditional flags ---
    investigation_ongoing: bool
    regulator_engaged: bool
    # v1.3: qualitative independent-support floor is binding — the composite
    # is held at the floor by the qualitative case rather than the blend.
    qual_support_floor_applied: bool

    # --- Open factual questions ---
    auto_open_questions: tuple[str, ...]
    counsel_open_questions: tuple[str, ...]

    # --- Weight-sensitivity summary (condensed for the memo) ---
    sensitivity_flips_count: int
    sensitivity_max_delta_str: str

    # --- Placeholder tags (pre-formatted bold) ---
    placeholder_review: str
    placeholder_tbc: str
    placeholder_unknown: str


# ---------------------------------------------------------------------------
# Helpers — formatting
# ---------------------------------------------------------------------------
_GERDING_DISPLAY_LABELS: "MappingProxyType[GerdingFactor, str]" = MappingProxyType({
    GerdingFactor.REPUTATION: "Reputation",
    GerdingFactor.CUSTOMER_VENDOR_RELATIONSHIPS: "Customer / Vendor Relationships",
    GerdingFactor.COMPETITIVENESS: "Competitiveness",
    GerdingFactor.LITIGATION_REGULATORY: "Litigation / Regulatory Likelihood",
})

_QUANT_DISPLAY_LABELS: "MappingProxyType[str, str]" = MappingProxyType({
    "ale_vs_revenue": "ALE vs. period revenue",
    "regulatory_fine_exposure": "Regulatory fine exposure",
    "customer_count_exposed": "Customer count exposed",
    "business_interruption_days": "Business-interruption days",
})


def _format_dollars_exact(amount: float) -> str:
    """``$13,676,391``-style — every digit visible, comma-thousands."""
    return f"${amount:,.0f}"


def _format_dollars_rounded(amount: float) -> str:
    """Short scale: ``$13.7 million`` / ``$2.4 billion`` / ``$0`` etc.
    Chooses the unit that puts the leading digit between 1 and 999."""
    if amount == 0:
        return "$0"
    abs_amt = abs(amount)
    sign = "-" if amount < 0 else ""
    if abs_amt >= 1_000_000_000:
        return f"{sign}${abs_amt / 1_000_000_000:,.1f} billion"
    if abs_amt >= 1_000_000:
        return f"{sign}${abs_amt / 1_000_000:,.1f} million"
    if abs_amt >= 1_000:
        return f"{sign}${abs_amt / 1_000:,.1f} thousand"
    return f"{sign}${abs_amt:,.0f}"


def _format_date_long(d: date) -> str:
    """``March 14, 2026`` — long form for memo and 8-K prose.

    Built without glibc-only ``%-d`` so Windows/macOS demos render the
    same date string as Linux.
    """
    return f"{d.strftime('%B')} {d.day}, {d.year}"


def _format_severity_label(severity: str) -> str:
    """``severe`` → ``Severe``."""
    return severity.capitalize()


def _format_confidence_label(confidence: str) -> str:
    return confidence.capitalize()


# ---------------------------------------------------------------------------
# Helpers — auto open questions
# ---------------------------------------------------------------------------
def _wide_but_not_degenerate(pert) -> bool:
    """is_wide treats min==0 as inf-wide so the scorer always flags
    underspecified lower bounds. But a PERT(0, 0, 0) is a deliberate
    point estimate of zero (e.g., 'no regulatory exposure') — not an
    underspecified input. Exclude degenerate cases from the open-questions
    auto-surfacing."""
    if pert.min == pert.max:
        return False
    return pert.is_wide


_FAIR_PERT_LABELS: "MappingProxyType[str, str]" = MappingProxyType({
    "threat_event_frequency": "Threat Event Frequency",
    "vulnerability": "Vulnerability",
    "primary_loss_magnitude": "Primary Loss Magnitude",
    "secondary_loss_magnitude": "Secondary Loss Magnitude",
})


def _build_auto_open_questions(
    inputs: MaterialityInputs,
    determination: Determination,
) -> tuple[str, ...]:
    """Per the recommended (deferred-to-pause-gate) rule:
      - one question per wide non-degenerate quant PERT
        (FAIR inputs + regulatory_exposure);
      - one question per qualitative factor flagged confidence == 'low'.
    """
    questions: list[str] = []

    # FAIR PERTs — pulled via the determination's incident reference is
    # not possible (Determination doesn't carry FAIRInputs); instead we
    # don't have the original FAIRInputs here either. Punt: we have
    # inputs.regulatory_exposure (which we own) and the qualitative
    # confidence; FAIR-PERT-wideness questions would require carrying
    # FAIRInputs through the determination. Surface only what we can
    # determine from (inputs, determination); FAIR-PERT-wideness is a
    # future enhancement requiring a small Determination addition.
    reg = inputs.regulatory_exposure
    if _wide_but_not_degenerate(reg):
        questions.append(
            f"Regulatory fine exposure PERT spans "
            f"{_format_dollars_rounded(reg.min)} to "
            f"{_format_dollars_rounded(reg.max)} "
            f"({reg.range_ratio:.1f}x). What additional diligence "
            "(notified regimes, peer-precedent fine ranges, retained "
            "regulatory counsel) would tighten the range?"
        )

    # Qualitative low-confidence factors
    for factor in GerdingFactor:
        qf = inputs.qualitative.factors[factor]
        if qf.confidence == "low":
            label = _GERDING_DISPLAY_LABELS[factor]
            questions.append(
                f"Counsel flagged low input confidence on the "
                f"{label} factor (evidence: \"{qf.evidence_notes}\"). "
                "What additional diligence would raise the input "
                "confidence to medium or high?"
            )

    return tuple(questions)


# ---------------------------------------------------------------------------
# Helpers — per-factor rows
# ---------------------------------------------------------------------------
def _build_per_factor_rows(
    inputs: MaterialityInputs,
    determination: Determination,
) -> tuple[FactorRow, ...]:
    """Build one row per sub-factor for the per-factor reasoning table.

    Quant scores in the row use the engine's score-curve functions
    evaluated at the headline values (FAIR ALE for ale_vs_revenue and
    regulatory PERT mode for regulatory_fine_exposure; deterministic
    inputs for the other two). These are close-but-not-identical to the
    composite's MC-mean per-factor contribution; the table is
    illustrative, and the formal source remains the composite.

    Quant rows follow ``applicable_quant_weights`` — structurally
    inapplicable factors (no fine / no PII) are omitted and remaining
    weights are the renormalized values the scorer actually used.
    """
    incident = inputs.incident
    ale = determination.fair_ale

    rows: list[FactorRow] = []

    # Quant rows (applicable set only, renormalized weights).
    quant_scores: dict[str, float] = {
        "ale_vs_revenue": float(
            score_ale_vs_revenue(ale, incident.assessment_period_revenue_usd)
        ),
        "regulatory_fine_exposure": float(
            score_regulatory_fine(
                inputs.regulatory_exposure.most_likely,
                incident.net_income_usd,
            )
        ),
        "customer_count_exposed": score_customer_exposure(
            incident.customers_exposed, incident.total_customer_count
        ),
        "business_interruption_days": score_business_interruption_days(
            incident.business_interruption_days
        ),
    }
    applicable = applicable_quant_weights(inputs)
    for name, weight in applicable.items():
        score = quant_scores[name]
        contribution = score * weight
        reasoning = _quant_reasoning_blurb(
            name=name, inputs=inputs, determination=determination, score=score
        )
        rows.append(
            FactorRow(
                label=_QUANT_DISPLAY_LABELS[name],
                kind="Quantitative",
                score_str=f"{score:.2f}",
                weight_str=f"{weight:.2f}",
                contribution_str=f"{contribution:.3f}",
                confidence="—",
                reasoning=reasoning,
            )
        )

    # Qual rows (in canonical Gerding order via QUAL_WEIGHTS iteration)
    for factor, weight in QUAL_WEIGHTS.items():
        qf = inputs.qualitative.factors[factor]
        score = SEVERITY_SCORES[qf.severity]
        contribution = score * weight
        rows.append(
            FactorRow(
                label=_GERDING_DISPLAY_LABELS[factor],
                kind="Qualitative",
                score_str=f"{score:.2f}",
                weight_str=f"{weight:.2f}",
                contribution_str=f"{contribution:.3f}",
                confidence=_format_confidence_label(qf.confidence),
                reasoning=f"{_format_severity_label(qf.severity)}. {qf.evidence_notes}",
            )
        )

    return tuple(rows)


def _quant_reasoning_blurb(
    *,
    name: str,
    inputs: MaterialityInputs,
    determination: Determination,
    score: float,
) -> str:
    incident = inputs.incident
    if name == "ale_vs_revenue":
        period_revenue = incident.assessment_period_revenue_usd
        ratio = determination.fair_ale / period_revenue
        months = incident.loss_assessment_period_months
        period_phrase = {3: "quarterly", 6: "half-year", 12: "annual"}.get(
            months, f"{months}-month"
        )
        return (
            f"ALE of {_format_dollars_rounded(determination.fair_ale)} "
            f"against {period_phrase} revenue of "
            f"{_format_dollars_rounded(period_revenue)} "
            f"= {ratio:.1%}. Score curve places this at {score:.2f}."
        )
    if name == "regulatory_fine_exposure":
        ni_abs = abs(incident.net_income_usd)
        fine_mode = inputs.regulatory_exposure.most_likely
        if ni_abs == 0.0:
            return (
                f"Regulatory fine modal exposure of "
                f"{_format_dollars_rounded(fine_mode)}; net income is "
                "zero so the ratio saturates at 1.00."
            )
        ratio = fine_mode / ni_abs
        return (
            f"Regulatory fine modal exposure of "
            f"{_format_dollars_rounded(fine_mode)} against |net income| "
            f"of {_format_dollars_rounded(ni_abs)} = {ratio:.1%}. "
            f"Score curve places this at {score:.2f}."
        )
    if name == "customer_count_exposed":
        ratio = incident.customers_exposed / incident.total_customer_count
        return (
            f"{incident.customers_exposed:,} of "
            f"{incident.total_customer_count:,} customers exposed "
            f"({ratio:.1%}). Score curve places this at {score:.2f}."
        )
    if name == "business_interruption_days":
        return (
            f"Business interruption of "
            f"{incident.business_interruption_days:g} day(s). Score "
            f"curve places this at {score:.2f}."
        )
    return f"(score: {score:.2f})"  # unreachable while default.py is canonical


# ---------------------------------------------------------------------------
# build_render_context
# ---------------------------------------------------------------------------
def build_render_context(
    inputs: MaterialityInputs,
    determination: Determination,
    *,
    render_date: date | None = None,
) -> RenderContext:
    """Translate (inputs, determination) into a flat RenderContext.

    Pure function: identical arguments produce identical output. The
    optional render_date defaults to the incident_date so two runs on
    the same incident are byte-identical for the audit-trail
    requirement; pass an explicit render_date when rendering for filing
    so the memo's DATE slot reflects the actual render time.
    """
    incident = inputs.incident
    score = determination.score
    render_date = render_date or incident.incident_date

    # Customer exposure percent
    cust_pct = incident.customers_exposed / incident.total_customer_count
    customer_exposure_pct = f"{cust_pct:.1%}"
    customers_exposed_str = f"{incident.customers_exposed:,}"

    # Business interruption
    bi_days = incident.business_interruption_days
    if bi_days == 0:
        business_interruption_str = "no business interruption reported"
    elif bi_days == 1.0:
        business_interruption_str = "1 day"
    else:
        business_interruption_str = f"{bi_days:g} days"

    # MC percentages (pre-formatted strings)
    p_material_pct = format_probability_pct(determination.p_material_mc)
    p_not_material_pct = format_probability_pct(determination.p_not_material_mc)
    p_indeterminate_pct = format_probability_pct(
        determination.p_indeterminate_mc
    )
    p5, p95 = determination.composite_score_mc_p5_p95

    # Verdict phrasing
    verdict_phrase = VERDICT_PHRASES[determination.verdict]

    # Conditional flags
    investigation_ongoing = (
        determination.verdict == "indeterminate_pending_investigation"
    )
    qual_lit_reg = inputs.qualitative.factors[
        GerdingFactor.LITIGATION_REGULATORY
    ]
    regulator_engaged = qual_lit_reg.severity in ("high", "severe")
    qual_confidence_low = determination.qual_subscore_confidence == "low"

    # Factor labels (human-readable, in canonical Gerding order)
    factors_driving_low_confidence_labels = tuple(
        _GERDING_DISPLAY_LABELS[f]
        for f in determination.factors_driving_low_confidence
    )

    # 8-K body block: counsel-supplied 8-K-voice text used verbatim when
    # provided; otherwise the raw incident_summary with a sentence-final
    # TBC marker so the partner sees that the 8-K voice rewrite is still
    # owed before filing.
    if inputs.incident_disclosure_text is not None:
        incident_disclosure_block = inputs.incident_disclosure_text
    else:
        incident_disclosure_block = (
            f"{incident.incident_summary} "
            f"{render_placeholder(TO_BE_CONFIRMED)}"
        )

    # Per-factor rows
    per_factor_rows = _build_per_factor_rows(inputs, determination)

    # Open questions
    auto_open_questions = _build_auto_open_questions(inputs, determination)

    # Weight-sensitivity summary
    flips_count = sum(
        1 for r in determination.weight_sensitivity_rows if r.flips_verdict
    )
    if determination.weight_sensitivity_rows:
        max_delta = max(
            abs(r.delta_composite) for r in determination.weight_sensitivity_rows
        )
        sensitivity_max_delta_str = f"{max_delta:+.4f}"
    else:
        sensitivity_max_delta_str = "n/a"

    # Memo header — pulled from inputs.memo (MemoMetadata Pydantic field
    # on MaterialityInputs). Defaults to bold-[TO BE CONFIRMED] if the
    # field is omitted; populated per matter when the fixture supplies it.
    memo_to_val = inputs.memo.to
    memo_from_val = inputs.memo.from_
    # Resolve the partner-style lowercase [date] fill marker in the memo
    # subject to the incident date so it never leaks into the rendered memo
    # (v1.1 findings #5b). The loud uppercase [TO BE CONFIRMED] tags are
    # intentional placeholders and are left untouched.
    memo_re_val = inputs.memo.re.replace(
        "[date]", _format_date_long(incident.incident_date)
    )

    return RenderContext(
        # Identity / dates
        incident_id=incident.incident_id,
        incident_date_iso=incident.incident_date.isoformat(),
        incident_date_long=_format_date_long(incident.incident_date),
        render_date_iso=render_date.isoformat(),
        render_date_long=_format_date_long(render_date),
        rubric_name=score.rubric_name,
        # Issuer
        entity_name=incident.entity_name,
        ticker=incident.ticker,
        # Incident facts
        incident_summary=incident.incident_summary,
        incident_disclosure_block=incident_disclosure_block,
        annual_revenue_exact=_format_dollars_exact(incident.annual_revenue_usd),
        annual_revenue_rounded=_format_dollars_rounded(incident.annual_revenue_usd),
        net_income_exact=_format_dollars_exact(incident.net_income_usd),
        net_income_rounded=_format_dollars_rounded(incident.net_income_usd),
        total_customer_count_str=f"{incident.total_customer_count:,}",
        customers_exposed_str=customers_exposed_str,
        customer_exposure_pct=customer_exposure_pct,
        business_interruption_str=business_interruption_str,
        # Memo header (from inputs.memo, populated per matter)
        memo_to=memo_to_val,
        memo_from=memo_from_val,
        memo_re=memo_re_val,
        # Determination headline
        verdict=determination.verdict,
        verdict_phrase=verdict_phrase,
        composite_str=f"{score.composite:.4f}",
        quant_subscore_str=f"{score.quant_subscore:.4f}",
        qual_subscore_str=f"{score.qual_subscore:.4f}",
        threshold_material_str=f"{score.thresholds.material:.2f}",
        threshold_not_material_str=f"{score.thresholds.not_material:.2f}",
        rubric_w_q_str=f"{score.rubric_config.w_q:.2f}",
        rubric_w_l_str=f"{score.rubric_config.w_l:.2f}",
        qual_support_floor_applied=score.qual_support_floor_applied,
        # MC propagation
        p_material_pct=p_material_pct,
        p_not_material_pct=p_not_material_pct,
        p_indeterminate_pct=p_indeterminate_pct,
        composite_p5_str=f"{p5:.4f}",
        composite_p95_str=f"{p95:.4f}",
        # FAIR
        ale_exact=_format_dollars_exact(determination.fair_ale),
        ale_rounded=_format_dollars_rounded(determination.fair_ale),
        p50_exact=_format_dollars_exact(determination.fair_p50),
        p50_rounded=_format_dollars_rounded(determination.fair_p50),
        var95_exact=_format_dollars_exact(determination.fair_var95),
        var95_rounded=_format_dollars_rounded(determination.fair_var95),
        var99_exact=_format_dollars_exact(determination.fair_var99),
        var99_rounded=_format_dollars_rounded(determination.fair_var99),
        n_iterations_str=f"{determination.fair_n_iterations:,}",
        fair_seed=determination.fair_seed,
        # Qualitative
        # Raw lowercase ('low' / 'medium' / 'high') so the memo template
        # can apply `| capitalize` at render time (separation of model
        # data from presentation).
        qual_subscore_confidence=determination.qual_subscore_confidence,
        qual_confidence_low=qual_confidence_low,
        factors_driving_low_confidence=factors_driving_low_confidence_labels,
        per_factor_rows=per_factor_rows,
        # Conditional flags
        investigation_ongoing=investigation_ongoing,
        regulator_engaged=regulator_engaged,
        # Open factual questions
        auto_open_questions=auto_open_questions,
        counsel_open_questions=(),  # Counsel adds these post-render
        # Weight-sensitivity summary
        sensitivity_flips_count=flips_count,
        sensitivity_max_delta_str=sensitivity_max_delta_str,
        # Placeholders (pre-formatted bold)
        placeholder_review=render_placeholder(ATTORNEY_REVIEW),
        placeholder_tbc=render_placeholder(TO_BE_CONFIRMED),
        placeholder_unknown=render_placeholder(FACT_NOT_YET_ESTABLISHED),
    )
