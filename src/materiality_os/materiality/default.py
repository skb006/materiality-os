"""default.v1 — canonical Materiality OS rubric weights.

This file is the engine's canonical scoring rubric. Every weight below
is documented with the legal and quantitative reasoning that anchors
it. A partner reviewing this file should be able to read it end-to-end
in under five minutes and either agree with each weight or override
specific ones for a specific matter — no hidden constants, no opaque
models. Treat this file as a legal exhibit, not a configuration blob;
it is the kind of artifact that gets screenshotted in a sales call and
that opposing counsel may cite if a determination is later challenged.

========================================================================
COMPOSITE FORMULA
========================================================================

    composite = max(
        w_q * quant_subscore + w_l * qual_subscore,   # co-equal blend
        qualitative_support_floor(qual_subscore),      # v1.3 floor
        operational_support_floor(...),                # v1.5 ops floor
    )

    where w_q, w_l live on RubricConfig (default 0.5 / 0.5 per Gerding
    2024's co-equal weighting), and quant_subscore / qual_subscore are
    weighted blends of the per-factor scores below.

    The QUALITATIVE INDEPENDENT-SUPPORT FLOOR (v1.3) is the second term of
    the max. The co-equal blend is an arithmetic mean, so a modest
    quantitative subscore mechanically *drags down* a strong qualitative
    subscore. That contradicts the operative holding of the Gerding
    statement (May 21, 2024): qualitative harm — follow-on
    litigation/regulatory exposure, reputational damage, customer- and
    vendor-relationship deterioration — can **independently** support a
    materiality determination even when the direct loss number is bounded.
    The floor encodes "independently": when the qualitative subscore alone
    reaches the upper band (>= 0.60, solidly above the 0.50 moderate
    midpoint toward "high"=0.75), the composite is held at or just above
    the material cutpoint (floor value 0.62) regardless of how small the
    quantitative loss is. Below the trigger, the floor is inert and the
    blend governs unchanged. The mechanism is one-directional and
    conservative: it can only raise a verdict toward material, never lower
    one, and the trigger sits above the most qualitatively-serious
    *not*-material incident in the calibration corpus — so it cannot
    manufacture a false-MATERIAL. See QualSupportFloor in scoring.py for
    the anchors and docs/CALIBRATION_v1.3_FINDINGS.md for the corpus
    evidence. When the floor is binding the determination flags it
    (qual_support_floor_applied) so the memo discloses that the composite
    is qualitative-support-driven rather than a pure blend.

    The OPERATIONAL INDEPENDENT-SUPPORT FLOOR (v1.5) is the third term.
    For zero-PII ops / vendor-disruption matters (customers_exposed == 0),
    multi-week business interruption can independently support
    materiality even when ALE/revenue is modest — the public disclosure
    fact is duration, not headcount. Soft INDET floor at BI>=12d;
    material floor at BI>=14d with Q>=0.50 (or BI>=12d with Q>=0.60).
    See OpsSupportFloor and docs/CALIBRATION_v1.5_FINDINGS.md.

========================================================================
QUANTITATIVE WEIGHTS (sum = 1.0)
========================================================================

ALE-vs-revenue (0.37)
    Still the largest single quant weight. Anchored to SAB 99's traditional
    materiality reference point: items reaching 5% of an income-statement
    benchmark are presumptively material. Annualized expected loss (ALE)
    measured against revenue is the headline number disclosure committees
    discuss on the next earnings call whether or not it triggers 8-K. v1.5
    trims 0.40→0.37 to fund the BI uplift below without changing the
    regulatory slot.

Regulatory fine exposure (0.25)
    Distinct from ALE because fines are not always captured in FAIR's
    primary/secondary loss magnitudes (the FAIR practitioner community
    explicitly treats regulatory exposure as a separate Secondary Loss
    component, and many engagements model it independently). Twenty-five
    percent reflects the post-2023 enforcement intensity — the Marriott,
    Equifax, and Capital One precedents established that fine exposure
    alone can drive disclosure obligations even when direct loss is
    bounded. Scored against net income because fines hit the income
    statement directly and SAB 99's 5%-of-NI anchor applies cleanly.

Customer count exposed (0.16)
    Independent of the financial loss number. v1.5 trims 0.20→0.16 and
    desaturates the score curve so headcount fraction alone cannot
    dominate the quant subscore (caesars 63% PII was over-driving INDET).
    Relationship harm remains partially on the qualitative side
    (customer_vendor_relationships).

Business-interruption days (0.22)
    v1.5 raises 0.15→0.22: for zero-PII ops / vendor incidents duration is
    the discrete public disclosure fact. Partially captured by FAIR primary
    loss and the customer-relationship qualitative, but the applicable-quant
    renorm previously over-weighted ALE. Breakpoints (1/3/7/14/30 days)
    unchanged.

========================================================================
QUALITATIVE WEIGHTS (sum = 1.0) — per Gerding May 21, 2024 statement
========================================================================

Litigation/regulatory likelihood (0.30)
    The largest qualitative weight. Gerding's May-2024 statement
    explicitly elevated follow-on litigation and regulatory action as a
    co-equal materiality factor, observing that the prospect of
    securities class actions, derivative suits, and regulatory inquiries
    can independently support a materiality determination even when
    direct loss is bounded. Often the most decision-pivotal qualitative
    factor because follow-on exposure compounds the underlying cost.

Customer/vendor relationships (0.25)
    Per Gerding: contract terminations, repricing, churn-driven revenue
    impact, and key-vendor renegotiation pressure. Twenty-five percent
    weight because relationship deterioration is often the
    "non-quantifiable" element that disclosure committees emphasize when
    quant factors are ambiguous. Distinguished from competitiveness by
    its bilateral, contract-driven nature — this captures the named
    customer and key vendor; competitiveness captures the broader market
    posture.

Reputation (0.25)
    Per Gerding: brand impact, media salience, ESG/governance ratings,
    talent pipeline, secondary investor-relations consequences. Tied
    with customer/vendor relationships at 25% because both reflect
    Gerding's elevation of relationship-based factors to the same tier
    as litigation exposure. Slightly under litigation because
    reputational effects are partly priced into the underlying facts as
    they become public, whereas litigation exposure compounds with each
    follow-on filing.

Competitiveness (0.20)
    Per Gerding: loss of competitive position attributable to the
    incident — exfiltration of pricing or product-roadmap data,
    disruption letting a competitor win share, security-posture
    disclosure relative to peers. The smallest qualitative weight (20%)
    because competitive harm typically requires specific articulation —
    generic "they'll know our security posture" claims do not move the
    needle, and the strongest competitive-harm fact patterns (confirmed
    trade-secret exfil with a known competitor beneficiary) are rare and
    well-handled by the litigation factor as well.

========================================================================
ATTORNEY REVIEW REQUIRED — DRAFT FOR DISCUSSION ONLY
========================================================================

Every output of the engine using this rubric is a draft for discussion
among counsel. Nothing here is legal advice. Firms are expected to fork
this rubric per-engagement and document any deviation.
"""
from __future__ import annotations

from types import MappingProxyType

from .inputs import GerdingFactor

RUBRIC_NAME: str = "default.v1"

# Quantitative sub-weights, keyed by string name so the determination
# orchestrator can iterate and the weight-sensitivity sweep can perturb
# each weight by name.
_QUANT_WEIGHTS_RAW: dict[str, float] = {
    # v1.5: modest BI uplift (0.15→0.22) with ale/cust trimmed so sum stays
    # 1.0. Duration is the public disclosure fact for zero-PII ops / vendor
    # incidents; the applicable-quant renorm previously over-weighted ALE.
    # See docs/CALIBRATION_v1.5_FINDINGS.md.
    "ale_vs_revenue": 0.37,
    "regulatory_fine_exposure": 0.25,
    "customer_count_exposed": 0.16,
    "business_interruption_days": 0.22,
}
QUANT_WEIGHTS: "MappingProxyType[str, float]" = MappingProxyType(
    _QUANT_WEIGHTS_RAW
)

# Qualitative sub-weights per Gerding May-2024 statement. Keyed by
# GerdingFactor so the orchestrator matches on enum, not string.
_QUAL_WEIGHTS_RAW: dict[GerdingFactor, float] = {
    GerdingFactor.LITIGATION_REGULATORY: 0.30,
    GerdingFactor.CUSTOMER_VENDOR_RELATIONSHIPS: 0.25,
    GerdingFactor.REPUTATION: 0.25,
    GerdingFactor.COMPETITIVENESS: 0.20,
}
QUAL_WEIGHTS: "MappingProxyType[GerdingFactor, float]" = MappingProxyType(
    _QUAL_WEIGHTS_RAW
)

# Import-time sanity checks. A weights table that does not sum to 1.0
# silently degrades the composite-score interpretation, so we fail loud.
_QUANT_SUM = sum(QUANT_WEIGHTS.values())
_QUAL_SUM = sum(QUAL_WEIGHTS.values())
assert abs(_QUANT_SUM - 1.0) < 1e-9, (
    f"default.v1 QUANT_WEIGHTS must sum to 1.0; got {_QUANT_SUM}. "
    "Adjust the per-weight values above before shipping."
)
assert abs(_QUAL_SUM - 1.0) < 1e-9, (
    f"default.v1 QUAL_WEIGHTS must sum to 1.0; got {_QUAL_SUM}. "
    "Adjust the per-weight values above before shipping."
)
