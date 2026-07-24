"""Memo per-factor table must use applicable (renormalized) quant weights.

When a quant factor is structurally inapplicable (no fine / no PII), the
scorer suppresses it via ``applicable_quant_weights``. The counsel-facing
memo table must omit those rows and show the same renormalized weights —
otherwise the table disagrees with the composite.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from materiality_os.cli import IncidentDossier
from materiality_os.drafting import build_render_context
from materiality_os.fair import simulate
from materiality_os.materiality import score_materiality
from materiality_os.materiality.determination import applicable_quant_weights

_CORPUS = Path(__file__).resolve().parents[1].parent / "incidents" / "calibration"

# Must match ``_QUANT_DISPLAY_LABELS`` in render_context.py.
_QUANT_LABELS = {
    "ale_vs_revenue": "ALE vs. period revenue",
    "regulatory_fine_exposure": "Regulatory fine exposure",
    "customer_count_exposed": "Customer count exposed",
    "business_interruption_days": "Business-interruption days",
}


def test_clorox_memo_omits_suppressed_quant_factors() -> None:
    """Clorox: customers_exposed == 0 → customer-count row absent; remaining
    quant weights sum to ~1.0 and match applicable_quant_weights."""
    dossier = IncidentDossier.model_validate(
        json.loads((_CORPUS / "clorox_2023.json").read_text())
    )
    inputs = dossier.materiality_inputs
    assert inputs.incident.customers_exposed == 0

    fair = simulate(dossier.fair_inputs, seed=42)
    det = score_materiality(inputs, fair)
    ctx = build_render_context(inputs, det)

    quant_rows = [r for r in ctx.per_factor_rows if r.kind == "Quantitative"]
    labels = {r.label for r in quant_rows}

    applicable = applicable_quant_weights(inputs)
    assert "customer_count_exposed" not in applicable
    assert _QUANT_LABELS["customer_count_exposed"] not in labels

    for name, weight in applicable.items():
        row = next(r for r in quant_rows if r.label == _QUANT_LABELS[name])
        assert float(row.weight_str) == pytest.approx(weight, abs=0.005)

    weight_sum = sum(float(r.weight_str) for r in quant_rows)
    assert abs(weight_sum - 1.0) < 0.02
