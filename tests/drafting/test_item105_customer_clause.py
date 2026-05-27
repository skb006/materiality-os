"""v1.1 findings #5a — the Item 1.05 customer-exposure sentence must not
render for an incident with no customer data exposed.

v1.0 emitted "approximately 0 of the Company's N customers ... (0.0%)" for an
operational / supply-chain incident (customers_exposed == 0), which reads as a
rendering bug in a filing draft. The template now gates that sentence on
``customers_exposed_str != "0"`` (zero always formats to exactly "0").

Both fixtures used here resolve to a 'material' verdict, so Item 1.05 renders
its full body in each case and the clause logic is exercised directly.
"""
from __future__ import annotations

import json
from pathlib import Path

from materiality_os.cli import IncidentDossier
from materiality_os.drafting import build_render_context, render_item_105
from materiality_os.fair import simulate
from materiality_os.materiality import score_materiality

_CORPUS = Path(__file__).resolve().parents[1].parent / "incidents" / "calibration"


def _render_item_105_from_dossier(name: str) -> str:
    dossier = IncidentDossier.model_validate(
        json.loads((_CORPUS / name).read_text())
    )
    fair_result = simulate(dossier.fair_inputs, seed=42)
    det = score_materiality(dossier.materiality_inputs, fair_result)
    ctx = build_render_context(dossier.materiality_inputs, det)
    return render_item_105(ctx)


def test_zero_exposure_suppresses_customer_clause() -> None:
    """Clorox: customers_exposed == 0 → no '0 of ... (0.0%)' sentence, but the
    incident-identification prose is still present."""
    out = _render_item_105_from_dossier("clorox_2023.json")
    assert "0 of the Company's" not in out
    assert "(0.0%" not in out
    assert "0.0% of the Company's customer base" not in out
    # surrounding prose untouched
    assert "identified a cybersecurity incident" in out


def test_nonzero_exposure_renders_customer_clause() -> None:
    """MGM: customers_exposed == 10,700,000 → the customer-exposure sentence
    renders with the count and percentage."""
    out = _render_item_105_from_dossier("mgm_2023.json")
    assert "customers are known or reasonably believed to have been affected" in out
    assert "of the Company's customer base)" in out
