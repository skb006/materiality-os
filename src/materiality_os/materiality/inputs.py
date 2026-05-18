"""Pydantic input schemas for the materiality scorer.

The scorer consumes:
  - an IncidentContext (financial / customer / business-interruption
    denominators the quant rubric needs);
  - a QualitativeFactors mapping (all four Gerding May-21-2024 factors,
    each with a severity grade, an evidence narrative, and an input
    confidence);
  - a regulatory-fine PERT estimate (required — corresponds to the
    `regulatory_fine_exposure` quant weight in `default.py`).

UserRole is the v2 architectural seam: v1.0 is law-firm-only, but the
field is wired through MaterialityInputs so adding ISSUER and AUDITOR
later is additive rather than a refactor.
"""
from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from materiality_os.fair import PERTEstimate


class GerdingFactor(StrEnum):
    """The four qualitative factors articulated by SEC Director of
    Corporation Finance Erik Gerding in his May 21, 2024 statement
    *Disclosure of Cybersecurity Incidents Determined To Be Material and
    Other Cybersecurity Incidents*.

    StrEnum keeps factor names typo-proof and JSON-serializable without
    conversion (a plain str works wherever the enum does).
    """

    REPUTATION = "reputation"
    CUSTOMER_VENDOR_RELATIONSHIPS = "customer_vendor_relationships"
    COMPETITIVENESS = "competitiveness"
    LITIGATION_REGULATORY = "litigation_regulatory"


class UserRole(StrEnum):
    """Caller role. v1.0 routes everything as LAW_FIRM; ISSUER and AUDITOR
    are reserved for v2 so the rubric and templates can vary by role
    without changing the scorer / drafter signatures."""

    LAW_FIRM = "law_firm"
    ISSUER = "issuer"
    AUDITOR = "auditor"


SeverityLabel = Literal["none", "low", "moderate", "high", "severe"]
"""Five-point ordinal severity scale; maps to 0..1 via SEVERITY_SCORES."""

ConfidenceLabel = Literal["low", "medium", "high"]
"""Per-factor input confidence. Aggregated by the determination layer into
a single Determination.qual_subscore_confidence using the worst-case rule
(any 'low' makes the aggregate 'low')."""


class QualitativeFactor(BaseModel):
    """A single Gerding factor as graded by counsel."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    severity: SeverityLabel = Field(
        description="Ordinal severity; mapped to a 0..1 score via "
        "materiality.scoring.SEVERITY_SCORES."
    )
    evidence_notes: str = Field(
        min_length=20,
        description="Lawyer-supplied narrative basis for the severity grade. "
        "Surfaces verbatim in the determination memo. The 20-char minimum "
        "is a guard against unsubstantiated grading, not a substantive "
        "review standard.",
    )
    confidence: ConfidenceLabel = Field(
        description="Per-factor input confidence; aggregated upward by the "
        "determination layer."
    )


class QualitativeFactors(BaseModel):
    """Mapping of all four Gerding factors. Missing any factor means
    counsel has not yet completed qualitative review, which is itself
    decision-blocking; we surface that as a validation error rather than
    silently scoring a partial rubric."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    factors: dict[GerdingFactor, QualitativeFactor] = Field(
        description="One entry per GerdingFactor. All four required."
    )

    @model_validator(mode="after")
    def _require_all_four(self) -> "QualitativeFactors":
        missing = set(GerdingFactor) - set(self.factors.keys())
        if missing:
            raise ValueError(
                "All four Gerding factors are required; missing: "
                f"{sorted(f.value for f in missing)}"
            )
        return self


class IncidentContext(BaseModel):
    """Financial, customer, and operational context the quantitative
    scorer consumes.

    Kept minimal for v1.0: the drafting layer will require additional
    narrative fields (event date, threat actor, exfil specifics, etc.)
    that do not enter the score and live on a separate incident-record
    schema.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    entity_name: str = Field(min_length=1, description="Issuer legal name.")
    ticker: str = Field(min_length=1, description="Trading symbol.")
    annual_revenue_usd: float = Field(
        gt=0.0,
        description="Most recent fiscal-year revenue (USD). Denominator "
        "for the ale_vs_revenue quant factor.",
    )
    net_income_usd: float = Field(
        description="Most recent fiscal-year net income (USD). Signed: "
        "loss-making issuers are common; the scorer uses abs() for ratio "
        "computations. Denominator for the regulatory_fine_exposure quant "
        "factor.",
    )
    total_customer_count: int = Field(
        gt=0,
        description="Approximate total customer count; denominator for the "
        "customer_count_exposed quant factor.",
    )
    customers_exposed: int = Field(
        ge=0,
        description="Approximate count of customers whose data is known or "
        "reasonably believed to have been exposed.",
    )
    business_interruption_days: float = Field(
        ge=0.0,
        description="Estimated business-interruption duration in days. "
        "Fractional values (e.g., 0.5 for 12 hours) accepted; rounded to "
        "the curve breakpoint inside scoring.score_business_interruption_days.",
    )
    incident_summary: str = Field(
        min_length=20,
        description="One-paragraph factual summary; surfaces verbatim in "
        "the determination memo.",
    )

    @model_validator(mode="after")
    def _customers_exposed_le_total(self) -> "IncidentContext":
        if self.customers_exposed > self.total_customer_count:
            raise ValueError(
                f"customers_exposed ({self.customers_exposed}) cannot exceed "
                f"total_customer_count ({self.total_customer_count})"
            )
        return self


class MaterialityInputs(BaseModel):
    """Top-level input bundle for score_materiality()."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    incident: IncidentContext
    qualitative: QualitativeFactors
    regulatory_exposure: PERTEstimate = Field(
        description="PERT estimate of expected regulatory fine exposure "
        "across all applicable regimes (USD). Required — corresponds to "
        "the fixed-weight regulatory_fine_exposure quant factor in "
        "default.py. Counsel with no current view should pass "
        "PERTEstimate(min=0, most_likely=0, max=0) explicitly as a "
        "documented zero-exposure position rather than omitting the field."
    )
    user_role: UserRole = Field(
        default=UserRole.LAW_FIRM,
        description="v2 seam: routes role-specific rubric and template "
        "variants without changing the scorer signature. v1.0 ignores "
        "non-LAW_FIRM values for the score itself but preserves the field "
        "for downstream drafting / audit-trail layers.",
    )
