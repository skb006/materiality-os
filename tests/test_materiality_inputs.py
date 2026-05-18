"""Tests for the materiality scorer input Pydantic models."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from materiality_os.fair import PERTEstimate
from materiality_os.materiality import (
    GerdingFactor,
    IncidentContext,
    MaterialityInputs,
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


def test_incident_context_is_frozen() -> None:
    ctx = _valid_incident()
    with pytest.raises(ValidationError):
        ctx.annual_revenue_usd = 2_000_000_000.0  # type: ignore[misc]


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
