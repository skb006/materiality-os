"""Pydantic input schema for a FAIR Monte Carlo run.

Models the four FAIR primary loss-event factors:
  - Threat Event Frequency (TEF): expected attempts per year
  - Vulnerability (Vuln): probability that an attempt becomes a loss event
  - Primary Loss Magnitude (PLM): direct loss per event, in USD
  - Secondary Loss Magnitude (SLM): downstream / reactive loss per event, USD

Loss Event Frequency (LEF) = TEF * Vuln (computed per iteration in
monte_carlo.simulate). Total loss magnitude per event = PLM + SLM.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .pert import PERTEstimate


class FAIRInputs(BaseModel):
    """Container for the four FAIR PERT inputs plus optional metadata."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    threat_event_frequency: PERTEstimate = Field(
        description="Attempts per year by the threat community against the asset."
    )
    vulnerability: PERTEstimate = Field(
        description="Probability that a single threat event causes a loss. "
        "Must lie in [0, 1] on all three points."
    )
    primary_loss_magnitude: PERTEstimate = Field(
        description="Direct loss per realized event (USD): incident response, "
        "data recovery, lost productivity, replacement assets."
    )
    secondary_loss_magnitude: PERTEstimate = Field(
        description="Secondary / reactive loss per realized event (USD): "
        "litigation, regulatory fines, customer churn, brand harm."
    )
    notes: str | None = Field(
        default=None,
        description="Free-form provenance — e.g., 'PLM ranges from IBM Cost of "
        "a Data Breach 2024, industrial sector.'",
    )

    @model_validator(mode="after")
    def _validate_vulnerability_bounds(self) -> "FAIRInputs":
        v = self.vulnerability
        if not (0.0 <= v.min <= v.max <= 1.0):
            raise ValueError(
                f"Vulnerability is a probability; min/max must lie in [0, 1]. "
                f"Got min={v.min}, max={v.max}."
            )
        return self

    def midpoint_ale(self) -> float:
        """Deterministic mid-point estimate: most_likely TEF * most_likely
        Vuln * (most_likely PLM + most_likely SLM). Used as a sanity anchor
        for the Monte Carlo output — true ALE should sit within ~2 orders
        of magnitude of this value."""
        return (
            self.threat_event_frequency.most_likely
            * self.vulnerability.most_likely
            * (
                self.primary_loss_magnitude.most_likely
                + self.secondary_loss_magnitude.most_likely
            )
        )
