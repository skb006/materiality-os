"""Conditional-block tests for item_105.md.j2 and memo.md.j2.

Investigation-ongoing block triggers when verdict is indeterminate
(criterion 5 — corrected per the user's direction). Regulator-engagement
block triggers when litigation/regulatory severity is high or severe
(criterion 11 / criterion 12 / spec deliverable 4).

Memo low-confidence callout triggers when aggregate qual confidence is
low (criterion 4).
"""
from __future__ import annotations

from materiality_os.drafting import (
    build_render_context,
    render_item_105,
    render_memo,
)
from materiality_os.materiality import score_materiality


INVESTIGATION_PHRASE: str = "investigation into the Incident remains ongoing"
REGULATOR_PHRASE: str = "applicable regulatory authorities"
LOW_CONFIDENCE_CALLOUT_HEADER: str = "Aggregate qualitative confidence: low"

# v1.1 findings #4: Item 1.05 renders its materiality-asserting body only for a
# 'material' verdict; any other verdict yields a NOT-FOR-FILING guard instead.
NOT_FOR_FILING_HEADER: str = "NOT FOR FILING"
# Distinctive to the material filing body's title line; absent from the guard.
ITEM_105_MATERIAL_BODY_TITLE: str = "Material Cybersecurity Incidents"


def _render_item_105(inputs, fair) -> str:
    det = score_materiality(inputs, fair)
    ctx = build_render_context(inputs, det)
    return render_item_105(ctx)


def _render_memo(inputs, fair) -> str:
    det = score_materiality(inputs, fair)
    ctx = build_render_context(inputs, det)
    return render_memo(ctx)


# --- Scenario A: material; lit_reg severe ---------------------------------
def test_scenario_a_item_105_includes_regulator_block(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    """A's litigation_regulatory severity is 'severe' → regulator block."""
    out = _render_item_105(scenario_a_inputs, scenario_a_fair_result)
    assert REGULATOR_PHRASE in out


def test_scenario_a_item_105_omits_investigation_block(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    """A's verdict is 'material' → no investigation-ongoing block."""
    out = _render_item_105(scenario_a_inputs, scenario_a_fair_result)
    assert INVESTIGATION_PHRASE not in out


# --- Scenario B: not_material; all severities low -------------------------
def test_scenario_b_item_105_omits_both_conditional_blocks(
    scenario_b_inputs, scenario_b_fair_result
) -> None:
    """B's verdict is 'not_material' and lit_reg severity is 'low' →
    neither conditional block."""
    out = _render_item_105(scenario_b_inputs, scenario_b_fair_result)
    assert INVESTIGATION_PHRASE not in out
    assert REGULATOR_PHRASE not in out


# --- Scenario C: indeterminate; all severities moderate -------------------
def test_scenario_c_item_105_includes_investigation_block(
    scenario_c_inputs, scenario_c_fair_result
) -> None:
    """C's verdict is 'indeterminate_pending_investigation' → triggers
    the investigation-ongoing block (verdict-based gate, not band-based)."""
    out = _render_item_105(scenario_c_inputs, scenario_c_fair_result)
    assert INVESTIGATION_PHRASE in out


def test_scenario_c_item_105_omits_regulator_block(
    scenario_c_inputs, scenario_c_fair_result
) -> None:
    """C's lit_reg severity is 'moderate' (below the high/severe gate) →
    no regulator-engagement block."""
    out = _render_item_105(scenario_c_inputs, scenario_c_fair_result)
    assert REGULATOR_PHRASE not in out


# --- v1.1 #4: Item 1.05 materiality-assertion gating ----------------------
def test_scenario_a_item_105_renders_material_body(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    """Material verdict → the full Item 1.05 filing body, no guard."""
    out = _render_item_105(scenario_a_inputs, scenario_a_fair_result)
    assert ITEM_105_MATERIAL_BODY_TITLE in out
    assert NOT_FOR_FILING_HEADER not in out


def test_scenario_b_item_105_renders_not_for_filing_guard(
    scenario_b_inputs, scenario_b_fair_result
) -> None:
    """not_material verdict → NOT-FOR-FILING guard, not the materiality body;
    the guard points counsel to the Item 8.01 voluntary-disclosure route."""
    out = _render_item_105(scenario_b_inputs, scenario_b_fair_result)
    assert NOT_FOR_FILING_HEADER in out
    assert ITEM_105_MATERIAL_BODY_TITLE not in out
    assert "Item 8.01" in out


def test_scenario_c_item_105_renders_not_for_filing_guard(
    scenario_c_inputs, scenario_c_fair_result
) -> None:
    """indeterminate verdict → NOT-FOR-FILING guard, not the materiality body."""
    out = _render_item_105(scenario_c_inputs, scenario_c_fair_result)
    assert NOT_FOR_FILING_HEADER in out
    assert ITEM_105_MATERIAL_BODY_TITLE not in out


# --- Memo low-confidence callout ------------------------------------------
def test_scenario_a_memo_omits_low_confidence_callout(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    """A has no low-confidence qual factor → no callout."""
    out = _render_memo(scenario_a_inputs, scenario_a_fair_result)
    assert LOW_CONFIDENCE_CALLOUT_HEADER not in out


def test_scenario_b_memo_omits_low_confidence_callout(
    scenario_b_inputs, scenario_b_fair_result
) -> None:
    """B has no low-confidence qual factor → no callout."""
    out = _render_memo(scenario_b_inputs, scenario_b_fair_result)
    assert LOW_CONFIDENCE_CALLOUT_HEADER not in out


def test_scenario_c_memo_surfaces_low_confidence_callout(
    scenario_c_inputs, scenario_c_fair_result
) -> None:
    """C's litigation_regulatory confidence is 'low' → callout fires and
    lists that factor by name (criterion 4)."""
    out = _render_memo(scenario_c_inputs, scenario_c_fair_result)
    assert LOW_CONFIDENCE_CALLOUT_HEADER in out
    assert "Litigation / Regulatory Likelihood" in out


def test_scenario_b_memo_renders_not_material_verdict_phrase(
    scenario_b_inputs, scenario_b_fair_result
) -> None:
    """Criterion 6: Scenario B's memo correctly renders the 'not material'
    determination with full reasoning."""
    out = _render_memo(scenario_b_inputs, scenario_b_fair_result)
    assert "Incident is not material to the Company" in out
    # And the per-factor table should still render (full reasoning):
    assert "| Factor | Kind |" in out


# --- Item 8.01 alternative — material-vs-non-material conditional ---------
# When the verdict is material, the 8.01 alt becomes a preserved-as-
# reference stub (the operative disclosure is the Item 1.05 draft). When
# the verdict is not_material or indeterminate, the 8.01 alt renders its
# original voluntary-disclosure prose.

ITEM_801_VOLUNTARY_PHRASE: str = (
    "voluntarily providing this disclosure under Item 8.01 of Form 8-K"
)
ITEM_801_MATERIAL_STUB_PHRASE: str = (
    "Item 1.05 draft (issued separately) is the operative disclosure"
)


def _render_item_801(inputs, fair) -> str:
    from materiality_os.drafting import render_item_801
    det = score_materiality(inputs, fair)
    ctx = build_render_context(inputs, det)
    return render_item_801(ctx)


def test_scenario_a_item_801_renders_material_stub_not_voluntary(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    """A's verdict is material → 8.01 alt should NOT claim voluntary
    disclosure; SHOULD note that 1.05 is operative."""
    out = _render_item_801(scenario_a_inputs, scenario_a_fair_result)
    assert ITEM_801_VOLUNTARY_PHRASE not in out
    assert ITEM_801_MATERIAL_STUB_PHRASE in out


def test_scenario_b_item_801_renders_voluntary_disclosure_prose(
    scenario_b_inputs, scenario_b_fair_result
) -> None:
    """B's verdict is not_material → 8.01 alt is the operative voluntary
    disclosure draft; should NOT carry the material-stub language."""
    out = _render_item_801(scenario_b_inputs, scenario_b_fair_result)
    assert ITEM_801_VOLUNTARY_PHRASE in out
    assert ITEM_801_MATERIAL_STUB_PHRASE not in out


def test_scenario_c_item_801_renders_voluntary_disclosure_prose(
    scenario_c_inputs, scenario_c_fair_result
) -> None:
    """C's verdict is indeterminate → voluntary-disclosure prose
    applies (counsel may file 8.01 alongside the pending investigation)."""
    out = _render_item_801(scenario_c_inputs, scenario_c_fair_result)
    assert ITEM_801_VOLUNTARY_PHRASE in out
    assert ITEM_801_MATERIAL_STUB_PHRASE not in out


# --- v1.3: qualitative independent-support floor disclosure ---------------
import json
from pathlib import Path

from materiality_os.fair import simulate

FLOOR_DISCLOSURE_PHRASE: str = "qualitative independent-support floor"
_CORPUS = Path(__file__).resolve().parents[2] / "incidents" / "calibration"


def test_memo_discloses_floor_when_binding() -> None:
    """cencora: floor is binding (strong qual, modest loss) → the memo must
    disclose that the composite is qualitative-support-driven."""
    from materiality_os.cli import IncidentDossier

    d = IncidentDossier.model_validate(
        json.loads((_CORPUS / "cencora_2024.json").read_text())
    )
    out = _render_memo(d.materiality_inputs, simulate(d.fair_inputs, seed=42))
    assert FLOOR_DISCLOSURE_PHRASE in out


def test_memo_omits_floor_disclosure_when_not_binding(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    """Scenario A triggers the floor (qual in the upper band) but its blend
    already clears it, so the floor is not binding and must NOT be
    disclosed as the operative figure."""
    out = _render_memo(scenario_a_inputs, scenario_a_fair_result)
    assert FLOOR_DISCLOSURE_PHRASE not in out
