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

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    model_validator,
)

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
    loss_assessment_period_months: int = Field(
        default=3,
        ge=1,
        le=12,
        description="Months of revenue the disclosed loss is assessed "
        "against in the ale_vs_revenue quant factor. A disclosed cyber loss "
        "is a discrete item that lands in the income-statement period it "
        "impacts; SAB-99's quantitative reference point is applied against "
        "THAT period, not a full year. Defaults to 3 — a single fiscal "
        "quarter, the modal disclosure window for a one-time cyber event "
        "(e.g. MGM's ~$100M Q3 EBITDAR impact). Set to 12 for a loss counsel "
        "expressly characterizes as a full-year impact, or to the relevant "
        "multi-quarter horizon. v1.0 implicitly used 12 (annual), diluting a "
        "quarter-sized shock ~4x below the SAB-99 anchor — see "
        "docs/CALIBRATION_v1.0_FINDINGS.md structural problem #2.",
    )
    incident_summary: str = Field(
        min_length=20,
        description="One-paragraph factual summary; surfaces verbatim in "
        "the determination memo.",
    )
    incident_date: date = Field(
        description="Date the incident was identified or occurred (whichever "
        "the disclosure clock runs from). Used as the DATE slot in the memo, "
        "as the cite date in the 8-K draft, and as the deterministic suffix "
        "in `incident_id`.",
    )

    @model_validator(mode="after")
    def _customers_exposed_le_total(self) -> "IncidentContext":
        if self.customers_exposed > self.total_customer_count:
            raise ValueError(
                f"customers_exposed ({self.customers_exposed}) cannot exceed "
                f"total_customer_count ({self.total_customer_count})"
            )
        return self

    @computed_field  # type: ignore[prop-decorator]
    @property
    def incident_id(self) -> str:
        """Deterministic engagement identifier of the form
        ``<3-char-ticker-prefix>-<YYYY-MM-DD>``. The ticker prefix is
        right-padded with ``X`` for tickers shorter than three characters
        (e.g., ``F`` → ``FXX``, ``CT`` → ``CTX``), so single- and
        two-letter symbols still resolve to a stable three-char prefix.

        The id is human-readable, predictable from facts a partner already
        knows, and stable across renders because both inputs are
        immutable on a frozen IncidentContext."""
        prefix = self.ticker.upper()[:3].ljust(3, "X")
        return f"{prefix}-{self.incident_date.isoformat()}"

    @property
    def assessment_period_revenue_usd(self) -> float:
        """Revenue over the loss-assessment period — the denominator for the
        ale_vs_revenue quant factor. ``annual_revenue_usd`` scaled by
        ``loss_assessment_period_months / 12`` (default 3 → one quarter).

        A plain property rather than a ``computed_field`` so it stays a
        derived convenience and does not alter the serialized IncidentContext
        shape. See ``loss_assessment_period_months`` for the rationale."""
        return self.annual_revenue_usd * self.loss_assessment_period_months / 12.0


class MemoMetadata(BaseModel):
    """Header metadata for the counsel-facing memorandum (TO / FROM / RE).

    Each field defaults to the bold-formatted [TO BE CONFIRMED] placeholder
    so a matter-empty MaterialityInputs renders a memo that loudly flags
    the missing header values for counsel to fill in. The bold formatting
    is baked into the default value to match the locked decision that all
    three placeholder tags render bold for visual scanning.

    The Python attribute is ``from_`` (``from`` is reserved); JSON uses
    the alias ``from`` for on-disk dossiers and dumps.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        populate_by_name=True,
    )

    to: str = Field(
        default="**[TO BE CONFIRMED]**",
        description="Memo recipient (typically the client's General "
        "Counsel or disclosure committee). Free-form string; rendered "
        "verbatim into the memo's TO slot.",
    )
    from_: str = Field(
        default="**[TO BE CONFIRMED]**",
        alias="from",
        serialization_alias="from",
        description="Memo author / engagement team. Trailing underscore "
        "on the Python attribute because `from` is reserved; JSON key "
        "is `from`.",
    )
    re: str = Field(
        default="**[TO BE CONFIRMED]**",
        description="Subject line. Free-form string; rendered verbatim "
        "into the memo's RE slot.",
    )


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
    memo: MemoMetadata = Field(
        default_factory=MemoMetadata,
        description="Header metadata for the counsel-facing memorandum "
        "(TO / FROM / RE). Defaults to all bold-[TO BE CONFIRMED] "
        "placeholders if omitted; populate per matter to render the memo "
        "with real header text.",
    )
    incident_disclosure_text: str | None = Field(
        default=None,
        description="8-K-voice rewrite of the incident_summary, supplied "
        "by counsel for the public filing draft. When None, the 8-K "
        "renders the raw incident_summary with a sentence-final "
        "[TO BE CONFIRMED] marker signaling that counsel must rewrite "
        "for 8-K voice before filing. When provided, used verbatim with "
        "no engine-added marker. The internal memorandum always uses the "
        "raw incident_summary regardless of this field.",
    )
