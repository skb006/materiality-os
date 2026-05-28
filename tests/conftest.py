"""Shared pytest fixtures for materiality-os tests.

The Northbridge fixtures below are the canonical test scenarios used by
the determination tests AND by the buyer-facing Scenario A demo gate
before each commit. Each scenario shares the same issuer (Northbridge
Industrial Holdings, Inc. / NBRX) but varies the operational facts so
the three land in different verdict bands:

  A  confirmed exfiltration + extended BI         → material
  B  phishing test failure + endpoint containment → not_material
  C  third-party SSO bug + ambiguous scope        → indeterminate_pending_investigation
"""
from __future__ import annotations

from datetime import date

import pytest

from materiality_os.fair import FAIRInputs, FAIRResult, PERTEstimate, simulate
from materiality_os.materiality import (
    GerdingFactor,
    IncidentContext,
    MaterialityInputs,
    MemoMetadata,
    QualitativeFactor,
    QualitativeFactors,
)


@pytest.fixture
def fixed_seed() -> int:
    """Single canonical seed reused across tests so Monte Carlo runs are
    bit-for-bit reproducible in CI."""
    return 42


# ---------------------------------------------------------------------------
# Northbridge baseline issuer
# ---------------------------------------------------------------------------
def _northbridge_memo() -> MemoMetadata:
    """Shared memo header metadata across all three Northbridge scenarios.
    The literal lowercase `[date]` in `re` is the partner-style fill-in
    marker counsel resolves per matter; it is intentionally NOT one of the
    three locked uppercase bracket tags."""
    return MemoMetadata(
        to="[GC, Northbridge Industrial Holdings]",
        from_="[Outside Counsel]",
        re="Materiality Determination — Cybersecurity Incident, [date]",
    )


def _northbridge_base_context(
    *,
    customers_exposed: int,
    business_interruption_days: float,
    incident_summary: str,
    incident_date: date,
) -> IncidentContext:
    """Shared issuer financials. Per-scenario operational facts differ."""
    return IncidentContext(
        entity_name="Northbridge Industrial Holdings, Inc.",
        ticker="NBRX",
        annual_revenue_usd=2_400_000_000.0,
        net_income_usd=180_000_000.0,
        total_customer_count=12_500,
        customers_exposed=customers_exposed,
        business_interruption_days=business_interruption_days,
        incident_summary=incident_summary,
        incident_date=incident_date,
    )


# ---------------------------------------------------------------------------
# Scenario A — material
# ---------------------------------------------------------------------------
@pytest.fixture
def scenario_a_fair_inputs() -> FAIRInputs:
    """High loss profile: ransomware with confirmed exfil, full ERP outage."""
    # Mirrored verbatim in ``incidents/scenario_a.json``; parity asserted by
    # ``tests/test_cli.py::test_scenario_a_json_matches_conftest_fair_inputs``.
    return FAIRInputs(
        threat_event_frequency=PERTEstimate(min=2.0, most_likely=5.0, max=12.0),
        vulnerability=PERTEstimate(min=0.10, most_likely=0.30, max=0.60),
        primary_loss_magnitude=PERTEstimate(
            min=10_000_000.0, most_likely=40_000_000.0, max=120_000_000.0
        ),
        secondary_loss_magnitude=PERTEstimate(
            min=20_000_000.0, most_likely=60_000_000.0, max=180_000_000.0
        ),
        notes="Scenario A — confirmed exfiltration, sector enforcement focus.",
    )


@pytest.fixture
def scenario_a_fair_result(
    scenario_a_fair_inputs: FAIRInputs, fixed_seed: int
) -> FAIRResult:
    return simulate(
        scenario_a_fair_inputs, n_iterations=10_000, seed=fixed_seed
    )


@pytest.fixture
def scenario_a_inputs() -> MaterialityInputs:
    # Mirrored verbatim in ``incidents/scenario_a.json``; parity asserted by
    # ``tests/test_cli.py::test_scenario_a_json_matches_conftest_materiality_inputs``.
    # Update the JSON file in lockstep when the facts here change.
    return MaterialityInputs(
        memo=_northbridge_memo(),
        incident=_northbridge_base_context(
            customers_exposed=3_500,
            business_interruption_days=5.0,
            incident_date=date(2026, 3, 14),
            incident_summary=(
                "Ransomware encryption of ERP cluster on 2026-03-14; "
                "confirmed exfiltration of ~3,500 customer contract records "
                "including pricing and counterparty terms; operations "
                "restored from immutable backups after 5 days."
            ),
        ),
        qualitative=QualitativeFactors(
            factors={
                GerdingFactor.REPUTATION: QualitativeFactor(
                    severity="severe",
                    evidence_notes=(
                        "Major industry-press coverage within 48 hours; "
                        "CEO email to top 200 customers drafted by "
                        "communications team."
                    ),
                    confidence="medium",
                ),
                GerdingFactor.CUSTOMER_VENDOR_RELATIONSHIPS: QualitativeFactor(
                    severity="high",
                    evidence_notes=(
                        "Three Tier-1 customer contracts have data-incident "
                        "notification clauses with 72-hour windows; two have "
                        "MAC-style termination rights."
                    ),
                    confidence="high",
                ),
                GerdingFactor.COMPETITIVENESS: QualitativeFactor(
                    severity="moderate",
                    evidence_notes=(
                        "Exfiltrated contract pricing data could disadvantage "
                        "Northbridge in next bid cycle with key OEM customers."
                    ),
                    confidence="medium",
                ),
                GerdingFactor.LITIGATION_REGULATORY: QualitativeFactor(
                    severity="severe",
                    evidence_notes=(
                        "State AG notification triggered in 8 states; FTC "
                        "sweep highly likely given record count and exfil "
                        "confirmation; shareholder derivative suit "
                        "anticipated."
                    ),
                    confidence="medium",
                ),
            }
        ),
        regulatory_exposure=PERTEstimate(
            min=3_000_000.0,
            most_likely=20_000_000.0,
            max=80_000_000.0,
        ),
        incident_disclosure_text=(
            "The incident involved unauthorized encryption of the "
            "Company's enterprise resource planning systems and the "
            "unauthorized acquisition of approximately 3,500 customer "
            "contract records, including pricing and counterparty terms. "
            "The Company restored affected operations from immutable "
            "backup systems."
        ),
    )


# ---------------------------------------------------------------------------
# Scenario B — not_material
# ---------------------------------------------------------------------------
@pytest.fixture
def scenario_b_fair_inputs() -> FAIRInputs:
    """Trivial loss profile: phishing test failure, no exfil."""
    return FAIRInputs(
        threat_event_frequency=PERTEstimate(min=0.5, most_likely=1.0, max=2.0),
        vulnerability=PERTEstimate(min=0.01, most_likely=0.05, max=0.10),
        primary_loss_magnitude=PERTEstimate(
            min=10_000.0, most_likely=50_000.0, max=200_000.0
        ),
        secondary_loss_magnitude=PERTEstimate(
            min=10_000.0, most_likely=50_000.0, max=200_000.0
        ),
        notes="Scenario B — phishing test failure, endpoint contained.",
    )


@pytest.fixture
def scenario_b_fair_result(
    scenario_b_fair_inputs: FAIRInputs, fixed_seed: int
) -> FAIRResult:
    return simulate(
        scenario_b_fair_inputs, n_iterations=10_000, seed=fixed_seed
    )


@pytest.fixture
def scenario_b_inputs() -> MaterialityInputs:
    return MaterialityInputs(
        memo=_northbridge_memo(),
        incident=_northbridge_base_context(
            customers_exposed=1,
            business_interruption_days=0.0,
            incident_date=date(2026, 4, 22),
            incident_summary=(
                "Single user clicked a phishing test that resembled a real "
                "vendor onboarding email; endpoint contained within 30 "
                "minutes; one customer record incidentally cached in the "
                "user's recent files. No exfiltration; no PII access."
            ),
        ),
        qualitative=QualitativeFactors(
            factors={
                GerdingFactor.REPUTATION: QualitativeFactor(
                    severity="low",
                    evidence_notes=(
                        "No external visibility; incident contained "
                        "internally with no customer notification required."
                    ),
                    confidence="high",
                ),
                GerdingFactor.CUSTOMER_VENDOR_RELATIONSHIPS: QualitativeFactor(
                    severity="low",
                    evidence_notes=(
                        "No notification triggers reached; no customer "
                        "impact identified in any contract or service line."
                    ),
                    confidence="high",
                ),
                GerdingFactor.COMPETITIVENESS: QualitativeFactor(
                    severity="low",
                    evidence_notes=(
                        "No exfiltration; no competitive information at "
                        "risk in any meaningful sense."
                    ),
                    confidence="high",
                ),
                GerdingFactor.LITIGATION_REGULATORY: QualitativeFactor(
                    severity="low",
                    evidence_notes=(
                        "No cognizable regulatory or litigation theory; "
                        "below all notification thresholds in every "
                        "applicable regime."
                    ),
                    confidence="high",
                ),
            }
        ),
        regulatory_exposure=PERTEstimate(
            min=0.0, most_likely=0.0, max=0.0
        ),
    )


# ---------------------------------------------------------------------------
# Scenario C — indeterminate (borderline)
# ---------------------------------------------------------------------------
@pytest.fixture
def scenario_c_fair_inputs() -> FAIRInputs:
    """Moderate loss profile with wide PERT spread reflecting scope ambiguity."""
    return FAIRInputs(
        threat_event_frequency=PERTEstimate(min=1.0, most_likely=3.0, max=8.0),
        vulnerability=PERTEstimate(min=0.05, most_likely=0.15, max=0.40),
        primary_loss_magnitude=PERTEstimate(
            min=2_000_000.0, most_likely=10_000_000.0, max=60_000_000.0
        ),
        secondary_loss_magnitude=PERTEstimate(
            min=3_000_000.0, most_likely=15_000_000.0, max=90_000_000.0
        ),
        notes="Scenario C — SSO bug, scope ambiguity from partial log loss. v1.2: max widened (60M / 90M) to reflect the upside tail from the partial-log-loss ambiguity; central PERT anchors held at v1.1 (10M / 15M most-likely) to avoid optical thumb-on-scale on the central estimate.",
    )


@pytest.fixture
def scenario_c_fair_result(
    scenario_c_fair_inputs: FAIRInputs, fixed_seed: int
) -> FAIRResult:
    return simulate(
        scenario_c_fair_inputs, n_iterations=10_000, seed=fixed_seed
    )


@pytest.fixture
def scenario_c_inputs() -> MaterialityInputs:
    return MaterialityInputs(
        memo=_northbridge_memo(),
        incident=_northbridge_base_context(
            customers_exposed=400,
            business_interruption_days=2.0,
            incident_date=date(2026, 4, 2),
            incident_summary=(
                "Third-party SSO provider disclosed an authentication-"
                "bypass bug that may have allowed limited customer-"
                "dashboard access during a 6-hour window on 2026-04-02. "
                "Authentication logs from the affected window were "
                "partially overwritten before preservation, leaving the "
                "exact scope ambiguous; preliminary estimate is ~400 "
                "customers accessed but firm confirmation blocked on "
                "forensic timeline."
            ),
        ),
        qualitative=QualitativeFactors(
            factors={
                GerdingFactor.REPUTATION: QualitativeFactor(
                    severity="moderate",
                    evidence_notes=(
                        "Trade-press coverage limited so far; vendor-"
                        "attributed incident reduces Northbridge-specific "
                        "reputational exposure."
                    ),
                    confidence="medium",
                ),
                GerdingFactor.CUSTOMER_VENDOR_RELATIONSHIPS: QualitativeFactor(
                    severity="moderate",
                    evidence_notes=(
                        "Customer notification triggered for the "
                        "conservative scope estimate; no contract "
                        "terminations indicated yet."
                    ),
                    confidence="medium",
                ),
                GerdingFactor.COMPETITIVENESS: QualitativeFactor(
                    severity="moderate",
                    evidence_notes=(
                        "Dashboard exposed customer-specific pricing views "
                        "but no aggregate roadmap; competitive harm bounded "
                        "but non-zero."
                    ),
                    confidence="medium",
                ),
                GerdingFactor.LITIGATION_REGULATORY: QualitativeFactor(
                    severity="high",
                    evidence_notes=(
                        "FTC notification possible but not yet required; "
                        "litigation prospects depend on confirmed scope, "
                        "which the partial log loss has made indeterminate "
                        "and creates a tail-heavy upper bound that counsel "
                        "grades 'high' on a precautionary basis."
                    ),
                    # Forensic uncertainty makes this factor's confidence
                    # the load-bearing one in C; aggregates qual_subscore_confidence
                    # to 'low' and surfaces in factors_driving_low_confidence.
                    confidence="low",
                ),
            }
        ),
        regulatory_exposure=PERTEstimate(
            min=500_000.0,
            most_likely=3_000_000.0,
            max=15_000_000.0,
        ),
    )
