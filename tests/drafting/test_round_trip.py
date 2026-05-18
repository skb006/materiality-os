"""Round-trip tests for the drafter.

Verifies that:
  - render_all() produces exactly 4 files under <output_dir>/<incident_id>/
  - The directory is created idempotently (second run overwrites cleanly)
  - The render_context.json snapshot round-trips byte-identically through
    render_from_context_json() (criterion #7)
  - All three scenarios complete the full pipeline (criterion #10)
"""
from __future__ import annotations

from pathlib import Path

import pytest

from materiality_os.drafting import (
    RenderContext,
    render_all,
    render_from_context_json,
)
from materiality_os.materiality import score_materiality


_EXPECTED_FILES: tuple[str, ...] = (
    "materiality_memo.md",
    "item_105_draft.md",
    "item_801_alternative_draft.md",
    "render_context.json",
)


@pytest.fixture(params=["a", "b", "c"])
def scenario_bundle(request, scenario_a_inputs, scenario_a_fair_result,
                    scenario_b_inputs, scenario_b_fair_result,
                    scenario_c_inputs, scenario_c_fair_result):
    """Parametrize tests over A/B/C without enumerating each pair manually."""
    bundles = {
        "a": (scenario_a_inputs, scenario_a_fair_result),
        "b": (scenario_b_inputs, scenario_b_fair_result),
        "c": (scenario_c_inputs, scenario_c_fair_result),
    }
    inputs, fair = bundles[request.param]
    return request.param, inputs, fair


def test_render_all_writes_four_files(scenario_bundle, tmp_path: Path) -> None:
    label, inputs, fair = scenario_bundle
    det = score_materiality(inputs, fair)
    paths = render_all(inputs, det, tmp_path)
    assert len(paths) == 4, f"Scenario {label}: expected 4 paths, got {len(paths)}"
    for p in paths:
        assert p.exists(), f"Scenario {label}: missing {p}"
        assert p.stat().st_size > 0, f"Scenario {label}: empty file {p}"


def test_incident_id_subdirectory_created(scenario_bundle, tmp_path: Path) -> None:
    label, inputs, fair = scenario_bundle
    det = score_materiality(inputs, fair)
    render_all(inputs, det, tmp_path)
    incident_dir = tmp_path / inputs.incident.incident_id
    assert incident_dir.is_dir(), f"Scenario {label}: incident dir not created"
    for name in _EXPECTED_FILES:
        assert (incident_dir / name).is_file(), (
            f"Scenario {label}: missing file {name} in {incident_dir}"
        )


def test_render_all_is_idempotent(scenario_bundle, tmp_path: Path) -> None:
    """Second render on the same incident overwrites cleanly, no append."""
    label, inputs, fair = scenario_bundle
    det = score_materiality(inputs, fair)
    paths_1 = render_all(inputs, det, tmp_path)
    sizes_1 = {p.name: p.stat().st_size for p in paths_1}
    paths_2 = render_all(inputs, det, tmp_path)
    sizes_2 = {p.name: p.stat().st_size for p in paths_2}
    assert sizes_1 == sizes_2, (
        f"Scenario {label}: second render changed file sizes "
        f"({sizes_1} → {sizes_2}) — likely append rather than overwrite"
    )


def test_render_context_json_round_trips_byte_identically(
    scenario_bundle, tmp_path: Path
) -> None:
    """Criterion #7: load render_context.json back into RenderContext,
    re-render the three .md drafts, expect byte-identical output."""
    label, inputs, fair = scenario_bundle
    det = score_materiality(inputs, fair)
    paths = render_all(inputs, det, tmp_path)
    by_name = {p.name: p for p in paths}

    re_rendered = render_from_context_json(by_name["render_context.json"])

    for md_name in (
        "materiality_memo.md",
        "item_105_draft.md",
        "item_801_alternative_draft.md",
    ):
        original = by_name[md_name].read_text()
        assert re_rendered[md_name] == original, (
            f"Scenario {label}: re-render of {md_name} differs from original"
        )


def test_render_context_json_loads_into_pydantic_model(
    scenario_bundle, tmp_path: Path
) -> None:
    label, inputs, fair = scenario_bundle
    det = score_materiality(inputs, fair)
    paths = render_all(inputs, det, tmp_path)
    json_path = next(p for p in paths if p.name == "render_context.json")
    import json

    payload = json.loads(json_path.read_text())
    ctx = RenderContext.model_validate(payload)
    assert ctx.incident_id == inputs.incident.incident_id
    assert ctx.verdict == det.verdict
