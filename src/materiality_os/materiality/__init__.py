"""Public materiality scoring API.

The drafting templates (next session) and the CLI consume MaterialityScore
and Determination directly. Treat this module's exports as the load-bearing
seam — renaming a name here breaks the drafter and the CLI.

Rubric weights live in `materiality_os.materiality.default`; that module
is the legal exhibit version of the rubric and should be cited (not
shadowed) in counsel-facing materials.
"""
from __future__ import annotations

from . import default
from .default import QUAL_WEIGHTS, QUANT_WEIGHTS, RUBRIC_NAME
from .determination import (
    Determination,
    MaterialityScore,
    Verdict,
    WeightSensitivityRow,
    score_materiality,
)
from .inputs import (
    ConfidenceLabel,
    GerdingFactor,
    IncidentContext,
    MaterialityInputs,
    MemoMetadata,
    QualitativeFactor,
    QualitativeFactors,
    SeverityLabel,
    UserRole,
)
from .scoring import (
    DEFAULT_RUBRIC_CONFIG,
    DEFAULT_THRESHOLDS,
    SEVERITY_SCORES,
    RubricConfig,
    Thresholds,
    score_ale_vs_revenue,
    score_business_interruption_days,
    score_customer_exposure,
    score_regulatory_fine,
)

__all__ = [
    # Inputs
    "GerdingFactor",
    "UserRole",
    "SeverityLabel",
    "ConfidenceLabel",
    "QualitativeFactor",
    "QualitativeFactors",
    "IncidentContext",
    "MemoMetadata",
    "MaterialityInputs",
    # Scoring primitives
    "SEVERITY_SCORES",
    "Thresholds",
    "RubricConfig",
    "DEFAULT_THRESHOLDS",
    "DEFAULT_RUBRIC_CONFIG",
    "score_ale_vs_revenue",
    "score_customer_exposure",
    "score_regulatory_fine",
    "score_business_interruption_days",
    # Rubric (default.v1)
    "default",
    "RUBRIC_NAME",
    "QUANT_WEIGHTS",
    "QUAL_WEIGHTS",
    # Determination
    "MaterialityScore",
    "WeightSensitivityRow",
    "Determination",
    "Verdict",
    "score_materiality",
]
