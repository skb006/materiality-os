"""Standalone macro renders — each macro produces sensible output
given a minimal RenderContext (criterion: 'each macro renders standalone
given a minimal context')."""
from __future__ import annotations

import pytest
from jinja2 import Environment, PackageLoader

from materiality_os.drafting import build_render_context
from materiality_os.materiality import score_materiality


def _env() -> Environment:
    """Same Environment shape the drafter uses; macros load from the
    package's templates/ subdir."""
    return Environment(
        loader=PackageLoader("materiality_os.drafting", "templates"),
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )


def _render_macro(macro_call: str, scenario_inputs, scenario_fair) -> str:
    """Render a 1-liner template that imports macros and calls the
    supplied expression (e.g., 'm.banner()')."""
    det = score_materiality(scenario_inputs, scenario_fair)
    ctx = build_render_context(scenario_inputs, det)
    src = "{% import '_macros.md.j2' as m with context %}" + "{{ " + macro_call + " }}"
    template = _env().from_string(src)
    return template.render(**ctx.model_dump())


# --- banner ---------------------------------------------------------------
def test_banner_macro_renders_review_tag_and_draft_text(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    out = _render_macro("m.banner()", scenario_a_inputs, scenario_a_fair_result)
    assert "**[ATTORNEY REVIEW REQUIRED]**" in out
    assert "DRAFT FOR DISCUSSION ONLY" in out


# --- fair_summary_paragraph -----------------------------------------------
def test_fair_summary_macro_includes_headline_figures(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    out = _render_macro(
        "m.fair_summary_paragraph()",
        scenario_a_inputs,
        scenario_a_fair_result,
    )
    assert "ALE" in out
    assert "P50" in out
    assert "95th-percentile" in out
    assert "99th-percentile" in out
    # The ALE figure should appear in $X.Y million/billion form
    assert "$" in out
    # And cite the iteration count + seed for reproducibility
    assert "10,000 iterations" in out
    assert "seed 42" in out


# --- per_factor_reasoning_table -------------------------------------------
def test_per_factor_table_renders_all_eight_rows(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    """4 quant rows + 4 qual rows = 8 data rows, plus header + separator."""
    out = _render_macro(
        "m.per_factor_reasoning_table()",
        scenario_a_inputs,
        scenario_a_fair_result,
    )
    # Markdown table data rows start with '|'
    data_rows = [
        line for line in out.splitlines()
        if line.startswith("|") and "---" not in line and "Factor" not in line
    ]
    assert len(data_rows) == 8, (
        f"Expected 8 factor rows; got {len(data_rows)}:\n{out}"
    )


def test_per_factor_table_contains_all_four_quant_labels(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    out = _render_macro(
        "m.per_factor_reasoning_table()",
        scenario_a_inputs,
        scenario_a_fair_result,
    )
    for label in (
        "ALE vs. period revenue",
        "Regulatory fine exposure",
        "Customer count exposed",
        "Business-interruption days",
    ):
        assert label in out, f"missing quant row {label!r}"


def test_per_factor_table_contains_all_four_gerding_labels(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    out = _render_macro(
        "m.per_factor_reasoning_table()",
        scenario_a_inputs,
        scenario_a_fair_result,
    )
    for label in (
        "Reputation",
        "Customer / Vendor Relationships",
        "Competitiveness",
        "Litigation / Regulatory Likelihood",
    ):
        assert label in out, f"missing qual row {label!r}"


# --- low_confidence_callout ----------------------------------------------
def test_low_confidence_callout_empty_when_qual_confidence_not_low(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    """A has no low-confidence factor → callout produces only whitespace."""
    out = _render_macro(
        "m.low_confidence_callout()",
        scenario_a_inputs,
        scenario_a_fair_result,
    )
    assert "Aggregate qualitative confidence" not in out
    # Allow blank lines / whitespace as macro output when condition is false.
    assert out.strip() == ""


def test_low_confidence_callout_lists_flagged_factor_when_qual_low(
    scenario_c_inputs, scenario_c_fair_result
) -> None:
    out = _render_macro(
        "m.low_confidence_callout()",
        scenario_c_inputs,
        scenario_c_fair_result,
    )
    assert "Aggregate qualitative confidence: low" in out
    assert "Litigation / Regulatory Likelihood" in out
    assert out.strip().startswith(">"), (
        "Low-confidence callout should be a markdown blockquote"
    )
