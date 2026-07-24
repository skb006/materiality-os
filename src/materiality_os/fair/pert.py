"""PERT-distribution inputs for FAIR Monte Carlo.

The Program Evaluation and Review Technique (PERT) distribution is a
re-parameterized Beta distribution defined by three points — minimum,
most-likely, and maximum — plus a shape parameter (lambda) controlling
peakedness around the mode. lambda=4 is the classical PERT; values >4
produce a sharper peak (higher confidence in the mode), values <4 flatter.

Reference: Vose, D. (2008). Risk Analysis: A Quantitative Guide, 3rd ed.,
pp. 405-407 (PERT and modified PERT formulations).
"""
from __future__ import annotations

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.stats import beta as scipy_beta

DEFAULT_LAMBDA: float = 4.0


class PERTEstimate(BaseModel):
    """A three-point estimate suitable for PERT sampling.

    All three values share the same units (events/year, dollars, etc.) —
    semantic bounds (e.g., vulnerability in [0, 1]) are enforced by the
    container that owns this estimate, not here.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    min: float = Field(ge=0.0, description="Lower bound of the estimate.")
    most_likely: float = Field(ge=0.0, description="Modal value.")
    max: float = Field(ge=0.0, description="Upper bound of the estimate.")
    confidence: float = Field(
        default=DEFAULT_LAMBDA,
        ge=1.0,
        le=20.0,
        description=(
            "PERT lambda. 4.0 is classical. Higher = sharper peak around "
            "most_likely (more confidence). Capped at 20 to avoid numerical "
            "issues."
        ),
    )

    @model_validator(mode="after")
    def _check_ordering(self) -> "PERTEstimate":
        if not (self.min <= self.most_likely <= self.max):
            raise ValueError(
                f"PERT requires min <= most_likely <= max; got "
                f"min={self.min}, most_likely={self.most_likely}, max={self.max}"
            )
        return self

    @property
    def midpoint(self) -> float:
        """Most-likely value, used as the deterministic mid-point input for
        sanity-checking Monte Carlo output."""
        return self.most_likely

    @property
    def range_ratio(self) -> float:
        """max / min — proxy for input uncertainty. Infinite when min is 0,
        which is itself a strong signal that the lower bound is unknown."""
        if self.min <= 0.0:
            return float("inf")
        return self.max / self.min

    @property
    def is_wide(self) -> bool:
        """True if the estimate spans more than an order of magnitude. The
        scorer treats wide inputs as structural unknowns worth surfacing
        to counsel — a 10x spread on PLM means we cannot tell a $1M from a
        $10M outcome, which is decision-relevant."""
        return self.range_ratio > 10.0

    def beta_shape_params(self) -> tuple[float, float]:
        """Return Beta(alpha, beta) shape parameters for the modified PERT
        formulation. Degenerate when min==max — caller must guard."""
        if self.max == self.min:
            return (1.0, 1.0)
        rng = self.max - self.min
        alpha = 1.0 + self.confidence * (self.most_likely - self.min) / rng
        beta_ = 1.0 + self.confidence * (self.max - self.most_likely) / rng
        return (alpha, beta_)


def sample_pert(
    estimate: PERTEstimate,
    n: int,
    rng: np.random.Generator,
) -> np.ndarray:
    """Draw n samples from the PERT distribution defined by estimate.

    Uses scipy.stats.beta with the modified-PERT shape parameters, then
    affine-scales to [min, max]. Returns a fresh 1-D ndarray of length n.
    """
    if estimate.max == estimate.min:
        return np.full(n, estimate.min, dtype=float)
    alpha, beta_ = estimate.beta_shape_params()
    # scipy_beta uses numpy's global RandomState by default; thread our
    # Generator through random_state for determinism.
    raw = scipy_beta.rvs(alpha, beta_, size=n, random_state=rng)
    return estimate.min + raw * (estimate.max - estimate.min)
