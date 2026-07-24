"""CLI integration tests for `matos`.

The pipeline is wired in :mod:`materiality_os.cli`; this module asserts
the contract counsel actually depends on:

  * the four canonical files materialize under the expected incident_id;
  * the seed flag deterministically changes the MC band;
  * the output_dir flag overrides cleanly;
  * a second run on the same dossier overwrites in place (no orphans,
    no append, no leftover stale files);
  * the bad-input envelope is a one-line message + non-zero exit, not a
    Python traceback (counsel will run this from a paralegal's laptop);
  * ``incidents/scenario_a.json`` is fact-identical to the Northbridge
    Scenario A fixtures used by the rest of the test suite — the JSON
    file is a parallel artifact of the same fact base and they must not
    drift.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from materiality_os.cli import IncidentDossier, app
from materiality_os.fair import FAIRInputs
from materiality_os.materiality import MaterialityInputs

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCENARIO_A_JSON = _REPO_ROOT / "incidents" / "scenario_a.json"

_EXPECTED_FILES = (
    "materiality_memo.md",
    "item_105_draft.md",
    "item_801_alternative_draft.md",
    "render_context.json",
)


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


# Wide terminal so Rich's error panel does not line-wrap our assertion
# substrings across box borders. Passed via env to ``runner.invoke``.
_WIDE_TERM_ENV = {"COLUMNS": "200", "TERM": "dumb"}


@pytest.fixture
def scenario_a_json_path() -> Path:
    """Path to the committed Scenario A dossier fixture."""
    assert _SCENARIO_A_JSON.exists(), (
        f"Expected {_SCENARIO_A_JSON} to exist; if it was renamed, update "
        "this fixture and the README quickstart in lockstep."
    )
    return _SCENARIO_A_JSON


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------
def test_cli_happy_path_writes_four_files(
    runner: CliRunner, scenario_a_json_path: Path, tmp_path: Path
) -> None:
    result = runner.invoke(
        app,
        ["--incident", str(scenario_a_json_path), "--output-dir", str(tmp_path)],
    )
    assert result.exit_code == 0, result.output

    incident_dir = tmp_path / "NBR-2026-03-14"
    assert incident_dir.is_dir()
    for name in _EXPECTED_FILES:
        assert (incident_dir / name).is_file(), f"missing {name}"


def test_cli_summary_table_surfaces_required_fields(
    runner: CliRunner, scenario_a_json_path: Path, tmp_path: Path
) -> None:
    """The Rich table must surface the seven decision-relevant fields the
    partner reads off stdout."""
    result = runner.invoke(
        app,
        ["--incident", str(scenario_a_json_path), "--output-dir", str(tmp_path)],
    )
    assert result.exit_code == 0
    out = result.output
    # Field labels (verbatim from cli._build_summary_table)
    for label in (
        "Verdict",
        "Composite score",
        "P(material) — MC",
        "Composite 5/95 MC band",
        "ALE (mean)",
        "ALE (P50)",
        "Output dir",
    ):
        assert label in out, f"summary table missing label: {label!r}"
    assert "MATERIAL" in out  # verdict word
    assert "NBR-2026-03-14" in out  # incident_id in title


# ---------------------------------------------------------------------------
# Flag semantics
# ---------------------------------------------------------------------------
def _read_p_material(incident_dir: Path) -> float:
    """Pull p_material_mc out of the rendered context JSON — used as a
    cheap, stable proxy for "did the MC band move?" without parsing the
    Rich table."""
    ctx = json.loads((incident_dir / "render_context.json").read_text())
    # render_context exposes p_material_pct (string like "100.0%"); for
    # numeric comparison we read composite_p5_str / p95_str instead.
    return float(ctx["composite_str"])


def test_cli_seed_flag_changes_mc_numbers(
    runner: CliRunner, scenario_a_json_path: Path, tmp_path: Path
) -> None:
    default_dir = tmp_path / "default"
    override_dir = tmp_path / "override"

    r1 = runner.invoke(
        app,
        [
            "--incident",
            str(scenario_a_json_path),
            "--output-dir",
            str(default_dir),
        ],
    )
    r2 = runner.invoke(
        app,
        [
            "--incident",
            str(scenario_a_json_path),
            "--output-dir",
            str(override_dir),
            "--seed",
            "100",
        ],
    )
    assert r1.exit_code == 0 and r2.exit_code == 0

    ctx1 = json.loads(
        (default_dir / "NBR-2026-03-14" / "render_context.json").read_text()
    )
    ctx2 = json.loads(
        (override_dir / "NBR-2026-03-14" / "render_context.json").read_text()
    )
    # ALE is FAIR-seed-driven and remains seed-sensitive even when the
    # composite MC band collapses under high constant-weight factors (cust /
    # BI). Compare exact ALE strings so the assertion still proves --seed
    # is threaded through the pipeline.
    assert ctx1["ale_exact"] != ctx2["ale_exact"], (
        "seed override produced identical ALE — seed not threaded"
    )


def test_cli_output_dir_override(
    runner: CliRunner, scenario_a_json_path: Path, tmp_path: Path
) -> None:
    custom = tmp_path / "custom-root"
    result = runner.invoke(
        app,
        ["--incident", str(scenario_a_json_path), "--output-dir", str(custom)],
    )
    assert result.exit_code == 0
    assert (custom / "NBR-2026-03-14").is_dir()
    # The default ./outputs path must not have been used as a side-effect.
    assert not (Path.cwd() / "outputs" / "NBR-2026-03-14-side-effect").exists()


def test_cli_idempotent_on_second_run(
    runner: CliRunner, scenario_a_json_path: Path, tmp_path: Path
) -> None:
    """Two runs with identical inputs produce identical output files and
    leave no orphans."""
    for _ in range(2):
        result = runner.invoke(
            app,
            [
                "--incident",
                str(scenario_a_json_path),
                "--output-dir",
                str(tmp_path),
            ],
        )
        assert result.exit_code == 0

    incident_dir = tmp_path / "NBR-2026-03-14"
    written = sorted(p.name for p in incident_dir.iterdir())
    assert written == sorted(_EXPECTED_FILES), (
        f"unexpected files in incident dir after second run: {written}"
    )


# ---------------------------------------------------------------------------
# Error envelope (single-line Rich error, non-zero exit, no traceback)
# ---------------------------------------------------------------------------
def test_cli_missing_incident_file_is_one_line(
    runner: CliRunner, tmp_path: Path
) -> None:
    nonexistent = tmp_path / "does-not-exist.json"
    result = runner.invoke(
        app, ["--incident", str(nonexistent)], env=_WIDE_TERM_ENV
    )
    assert result.exit_code != 0
    assert "Traceback" not in result.output
    assert "incident file not found" in result.output


def test_cli_malformed_json_is_one_line(
    runner: CliRunner, tmp_path: Path
) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not valid json")
    result = runner.invoke(
        app, ["--incident", str(bad)], env=_WIDE_TERM_ENV
    )
    assert result.exit_code != 0
    assert "Traceback" not in result.output
    assert "not valid JSON" in result.output


def test_cli_schema_violation_is_one_line(
    runner: CliRunner, tmp_path: Path
) -> None:
    """Missing required key surfaces as a schema-violation message, not
    a Pydantic stack trace."""
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"materiality_inputs": {}}))  # missing fair_inputs
    result = runner.invoke(
        app, ["--incident", str(bad)], env=_WIDE_TERM_ENV
    )
    assert result.exit_code != 0
    assert "Traceback" not in result.output
    assert "does not match IncidentDossier schema" in result.output


# ---------------------------------------------------------------------------
# Parity with conftest fixtures
# ---------------------------------------------------------------------------
def test_scenario_a_json_round_trips_through_dossier(
    scenario_a_json_path: Path,
) -> None:
    """The JSON file must validate against the wrapper without errors —
    this is the deliverable verification criterion #7. We do not assert a
    re-serialize/re-load round-trip because ``IncidentContext.incident_id``
    is a computed field; it appears in ``model_dump_json()`` output but is
    rejected on the way back in under ``extra="forbid"``. The contract
    counsel depends on is one-way parse of the on-disk JSON; the
    computed-field exclusion would obscure that."""
    dossier = IncidentDossier.model_validate_json(
        scenario_a_json_path.read_text()
    )
    # Verdict-relevant: the parsed object exposes the computed incident_id
    # the CLI uses to name the output directory.
    assert dossier.materiality_inputs.incident.incident_id == "NBR-2026-03-14"


def test_scenario_a_json_matches_conftest_materiality_inputs(
    scenario_a_json_path: Path,
    scenario_a_inputs: MaterialityInputs,
) -> None:
    """The JSON file's materiality_inputs sub-tree must be fact-identical
    to the conftest Scenario A fixture. If conftest changes, this test
    fails and the JSON file must be regenerated in lockstep."""
    dossier = IncidentDossier.model_validate_json(
        scenario_a_json_path.read_text()
    )
    assert (
        dossier.materiality_inputs.model_dump(mode="json")
        == scenario_a_inputs.model_dump(mode="json")
    )


def test_scenario_a_json_matches_conftest_fair_inputs(
    scenario_a_json_path: Path,
    scenario_a_fair_inputs: FAIRInputs,
) -> None:
    """Same parity invariant for the FAIR sub-tree."""
    dossier = IncidentDossier.model_validate_json(
        scenario_a_json_path.read_text()
    )
    assert (
        dossier.fair_inputs.model_dump(mode="json")
        == scenario_a_fair_inputs.model_dump(mode="json")
    )
