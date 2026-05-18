"""Public FAIR API.

The materiality scorer consumes `FAIRResult.ale` and the percentile
distribution; the notebook renders `exceedance_curve` and `samples`.
Treat this module's exports as the load-bearing seam — changing a name
here breaks the scorer and the drafting templates.
"""
from __future__ import annotations

from .inputs import FAIRInputs
from .monte_carlo import (
    DEFAULT_ITERATIONS,
    DEFAULT_SEED,
    EXCEEDANCE_CURVE_POINTS,
    REPORTED_PERCENTILES,
    FAIRResult,
    simulate,
)
from .pert import DEFAULT_LAMBDA, PERTEstimate, sample_pert

__all__ = [
    "PERTEstimate",
    "FAIRInputs",
    "FAIRResult",
    "simulate",
    "sample_pert",
    "DEFAULT_SEED",
    "DEFAULT_ITERATIONS",
    "DEFAULT_LAMBDA",
    "EXCEEDANCE_CURVE_POINTS",
    "REPORTED_PERCENTILES",
]
