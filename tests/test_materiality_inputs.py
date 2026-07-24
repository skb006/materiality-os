"""Tests for the materiality scorer input Pydantic models."""
from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from materiality_os.fair import PERTEstimate
from materiality_os.materiality import (
    GerdingFactor,
    IncidentContext,
    MaterialityInputs,
    MemoMetadata,
    QualitativeFactor,
    QualitativeFactors,
    UserRole,
)


# --- GerdingFactor / UserRole enums ---------------------------------------
def test_gerding_factor_has_exactly_four_canonical_values() -> None:
    values = {f.value for f in GerdingFactor}
    assert values == {
        "reputation",
        "customer_vendor_relationships",
        "competitiveness",
        "litigation_regulatory",
    }


def test_user_role_has_three_values_and_law_firm_is_first() -> None:
    values = list(UserRole)
    assert [v.value for v in values] == ["law_firm", "issuer", "auditor"]


# --- QualitativeFactor ----------------------------------------------------
def test_qualitative_factor_rejects_short_evidence_notes() -> None:
    """min_length=20 is the defensibility guard; under 20 chars must fail."""
    with pytest.raises(ValidationError, match="at least 20 characters"):
        QualitativeFactor(
            severity="high",
            evidence_notes="too short",
            confidence="medium",
        )


def test_qualitative_factor_accepts_exact_minimum_length() -> None:
    """20 chars exactly should pass — the bound is inclusive."""
    qf = QualitativeFactor(
        severity="moderate",
        evidence_notes="x" * 20,
        confidence="medium",
    )
    assert len(qf.evidence_notes) == 20


def test_qualitative_factor_rejects_invalid_severity() -> None:
    with pytest.raises(ValidationError):
        QualitativeFactor(
            severity="catastrophic",  # not in the 5-point scale
            evidence_notes="a" * 30,
            confidence="medium",
        )


def test_qualitative_factor_is_frozen() -> None:
    qf = QualitativeFactor(
        severity="low",
        evidence_notes="a" * 30,
        confidence="high",
    )
    with pytest.raises(ValidationError):
        qf.severity = "severe"  # type: ignore[misc]


# --- QualitativeFactors ---------------------------------------------------
def _all_factors_low() -> dict[GerdingFactor, QualitativeFactor]:
    return {
        f: QualitativeFactor(
            severity="low",
            evidence_notes="filler reasoning that satisfies min_length",
            confidence="high",
        )
        for f in GerdingFactor
    }


def test_qualitative_factors_requires_all_four() -> None:
    incomplete = _all_factors_low()
    del incomplete[GerdingFactor.REPUTATION]
    with pytest.raises(ValidationError, match="reputation"):
        QualitativeFactors(factors=incomplete)


def test_qualitative_factors_accepts_all_four() -> None:
    qf = QualitativeFactors(factors=_all_factors_low())
    assert set(qf.factors.keys()) == set(GerdingFactor)


# --- IncidentContext ------------------------------------------------------
def _valid_incident(**overrides) -> IncidentContext:
    """Build a valid context with sensible overrides."""
    base = dict(
        entity_name="Acme Corp",
        ticker="ACME",
        annual_revenue_usd=1_000_000_000.0,
        net_income_usd=100_000_000.0,
        total_customer_count=10_000,
        customers_exposed=500,
        business_interruption_days=1.0,
        incident_summary="A sufficiently long incident summary for tests.",
        incident_date=date(2026, 5, 18),
    )
    base.update(overrides)
    return IncidentContext(**base)


def test_incident_context_rejects_zero_revenue() -> None:
    with pytest.raises(ValidationError):
        _valid_incident(annual_revenue_usd=0.0)


def test_incident_context_allows_negative_net_income() -> None:
    """Loss-making issuers are valid; scorer handles the sign via abs()."""
    ctx = _valid_incident(net_income_usd=-50_000_000.0)
    assert ctx.net_income_usd == -50_000_000.0


def test_incident_context_rejects_zero_customer_count() -> None:
    with pytest.raises(ValidationError):
        _valid_incident(total_customer_count=0)


def test_incident_context_rejects_exposed_exceeding_total() -> None:
    with pytest.raises(ValidationError, match="cannot exceed"):
        _valid_incident(customers_exposed=10_001)


def test_incident_context_rejects_negative_bi_days() -> None:
    with pytest.raises(ValidationError):
        _valid_incident(business_interruption_days=-1.0)


def test_incident_context_rejects_short_summary() -> None:
    with pytest.raises(ValidationError, match="at least 20"):
        _valid_incident(incident_summary="too short")


def test_incident_context_requires_incident_date() -> None:
    """incident_date has no default; omitting it must fail validation."""
    base = dict(
        entity_name="Acme Corp",
        ticker="ACME",
        annual_revenue_usd=1_000_000_000.0,
        net_income_usd=100_000_000.0,
        total_customer_count=10_000,
        customers_exposed=500,
        business_interruption_days=1.0,
        incident_summary="A sufficiently long incident summary for tests.",
    )
    with pytest.raises(ValidationError, match="incident_date"):
        IncidentContext(**base)


def test_incident_context_is_frozen() -> None:
    ctx = _valid_incident()
    with pytest.raises(ValidationError):
        ctx.annual_revenue_usd = 2_000_000_000.0  # type: ignore[misc]


# --- IncidentContext.incident_id (computed) -------------------------------
def test_incident_id_derived_from_ticker_and_date() -> None:
    ctx = _valid_incident()  # ticker=ACME, date=2026-05-18
    assert ctx.incident_id == "ACM-2026-05-18"


def test_incident_id_pads_single_char_ticker_with_xx() -> None:
    """Single-letter tickers (e.g., F, T) right-pad with X to 3 chars."""
    ctx = _valid_incident(ticker="F", incident_date=date(2026, 1, 15))
    assert ctx.incident_id == "FXX-2026-01-15"


def test_incident_id_pads_two_char_ticker_with_x() -> None:
    """Two-letter tickers (e.g., CT, GE) right-pad with single X."""
    ctx = _valid_incident(ticker="CT", incident_date=date(2026, 1, 15))
    assert ctx.incident_id == "CTX-2026-01-15"


def test_incident_id_uppercases_lowercase_ticker() -> None:
    """Ticker case isn't preserved — the prefix is always uppercase."""
    ctx = _valid_incident(ticker="nbrx", incident_date=date(2026, 3, 14))
    assert ctx.incident_id == "NBR-2026-03-14"


def test_incident_id_present_in_model_dump() -> None:
    """computed_field must surface the id in serialization output so
    downstream code (CLI, audit-trail) can read it from model_dump()."""
    ctx = _valid_incident()
    payload = ctx.model_dump()
    assert payload["incident_id"] == "ACM-2026-05-18"


# --- MaterialityInputs ----------------------------------------------------
def test_materiality_inputs_requires_regulatory_exposure() -> None:
    """regulatory_exposure is REQUIRED in v1.0 — corresponds to the
    fixed-weight quant factor in default.py."""
    with pytest.raises(ValidationError, match="regulatory_exposure"):
        MaterialityInputs(
            incident=_valid_incident(),
            qualitative=QualitativeFactors(factors=_all_factors_low()),
        )


def test_materiality_inputs_default_user_role_is_law_firm() -> None:
    mi = MaterialityInputs(
        incident=_valid_incident(),
        qualitative=QualitativeFactors(factors=_all_factors_low()),
        regulatory_exposure=PERTEstimate(
            min=0.0, most_likely=0.0, max=0.0
        ),
    )
    assert mi.user_role == UserRole.LAW_FIRM


def test_materiality_inputs_accepts_explicit_zero_regulatory() -> None:
    """The 'no regulatory exposure' position must be expressible by
    passing PERT(0,0,0) explicitly — the field is required precisely so
    that the position is documented rather than implicit."""
    mi = MaterialityInputs(
        incident=_valid_incident(),
        qualitative=QualitativeFactors(factors=_all_factors_low()),
        regulatory_exposure=PERTEstimate(
            min=0.0, most_likely=0.0, max=0.0
        ),
    )
    assert mi.regulatory_exposure.most_likely == 0.0


# --- MemoMetadata ---------------------------------------------------------
_BOLD_TBC: str = "**[TO BE CONFIRMED]**"


def test_memo_metadata_defaults_are_bold_tbc_placeholder() -> None:
    """All three defaults are the bold-formatted [TO BE CONFIRMED] tag,
    matching the locked rendering rule for placeholders."""
    md = MemoMetadata()
    assert md.to == _BOLD_TBC
    assert md.from_ == _BOLD_TBC
    assert md.re == _BOLD_TBC


def test_memo_metadata_accepts_per_matter_overrides() -> None:
    md = MemoMetadata(
        to="GC, Acme Corp.",
        from_="Outside Counsel",
        re="Materiality Determination — XYZ Incident",
    )
    assert md.to == "GC, Acme Corp."
    assert md.from_ == "Outside Counsel"
    assert md.re == "Materiality Determination — XYZ Incident"


def test_memo_metadata_json_uses_from_alias() -> None:
    """On-disk JSON uses ``from``; Python attribute remains ``from_``."""
    md = MemoMetadata.model_validate(
        {"to": "GC", "from": "Outside Counsel", "re": "RE"}
    )
    assert md.from_ == "Outside Counsel"
    dumped = md.model_dump(by_alias=True)
    assert "from" in dumped
    assert "from_" not in dumped
    assert dumped["from"] == "Outside Counsel"


def test_memo_metadata_still_accepts_from_underscore_key() -> None:
    """Legacy dossiers with ``from_`` continue to load via populate_by_name."""
    md = MemoMetadata.model_validate(
        {"to": "GC", "from_": "OC", "re": "RE"}
    )
    assert md.from_ == "OC"


def test_memo_metadata_is_frozen() -> None:
    md = MemoMetadata()
    with pytest.raises(ValidationError):
        md.to = "something else"  # type: ignore[misc]


def test_materiality_inputs_default_memo_is_all_placeholders() -> None:
    mi = MaterialityInputs(
        incident=_valid_incident(),
        qualitative=QualitativeFactors(factors=_all_factors_low()),
        regulatory_exposure=PERTEstimate(min=0.0, most_likely=0.0, max=0.0),
    )
    assert mi.memo.to == _BOLD_TBC
    assert mi.memo.from_ == _BOLD_TBC
    assert mi.memo.re == _BOLD_TBC


def test_materiality_inputs_accepts_explicit_memo() -> None:
    md = MemoMetadata(to="GC", from_="OC", re="RE line")
    mi = MaterialityInputs(
        incident=_valid_incident(),
        qualitative=QualitativeFactors(factors=_all_factors_low()),
        regulatory_exposure=PERTEstimate(min=0.0, most_likely=0.0, max=0.0),
        memo=md,
    )
    assert mi.memo.to == "GC"
    assert mi.memo.from_ == "OC"
    assert mi.memo.re == "RE line"
