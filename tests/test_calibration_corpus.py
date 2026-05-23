"""Calibration corpus — verdict match-rate report (NON-GATING for v1.0).

This runs every dossier in ``incidents/calibration/`` through the real
pipeline (FAIR Monte Carlo → rubric scoring) at the CLI's default seed and
iteration count, and compares the engine's verdict to the documented ground
truth in the paired ``<name>.expected.json`` sidecar.

The corpus is six real, publicly-disclosed 8-K cybersecurity incidents whose
correct materiality outcome is known from the public record (see each sidecar
for citations and rationale, and ``docs/CALIBRATION_v1.0_FINDINGS.md`` for the
v1.0 diagnostic this corpus was built to capture).

IMPORTANT — this test does NOT fail on a verdict mismatch tonight. v1.0 is
known-miscalibrated; failing the suite on that would just be noise. The test
only asserts that every dossier loads and runs. It emits the match-rate table
so the regression is visible.

    TOMORROW (v1.1 gate): change ``GATING = False`` to ``True``. Once the
    rubric fixes land (see MEMORY.md v1.1 backlog), the corpus must reproduce
    every ground-truth verdict or the suite fails.

To print the table directly (pytest captures stdout by default)::

    python tests/test_calibration_corpus.py
    # or, within the suite:
    pytest -s tests/test_calibration_corpus.py
"""
from __future__ import annotations

import json
from pathlib import Path

from materiality_os.cli import IncidentDossier
from materiality_os.fair import simulate
from materiality_os.materiality import score_materiality

# Flip to True once v1.1 calibration fixes land — see module docstring.
GATING = False

# Mirror the CLI defaults so corpus numbers match `matos --incident ...`.
SEED = 42

CORPUS_DIR = Path(__file__).resolve().parents[1] / "incidents" / "calibration"

_VERDICT_SHORT = {
    "material": "MATERIAL",
    "not_material": "NOT_MATERIAL",
    "indeterminate_pending_investigation": "INDETERMINATE",
}


def _dossier_files() -> list[Path]:
    """Every corpus dossier (the .expected.json sidecars are excluded)."""
    return sorted(
        p
        for p in CORPUS_DIR.glob("*.json")
        if not p.name.endswith(".expected.json")
    )


def _run_one(dossier_path: Path) -> dict:
    """Run a single dossier and pair it with its ground-truth sidecar."""
    sidecar = CORPUS_DIR / f"{dossier_path.stem}.expected.json"
    expected = json.loads(sidecar.read_text())

    dossier = IncidentDossier.model_validate(json.loads(dossier_path.read_text()))
    fair_result = simulate(dossier.fair_inputs, seed=SEED)
    determination = score_materiality(dossier.materiality_inputs, fair_result)

    return {
        "case": dossier_path.stem,
        "incident_id": dossier.materiality_inputs.incident.incident_id,
        "expected": expected["expected_verdict"],
        "actual": determination.verdict,
        "composite": determination.score.composite,
        "p_material": determination.p_material_mc,
        "match": determination.verdict == expected["expected_verdict"],
    }


def run_corpus() -> list[dict]:
    return [_run_one(p) for p in _dossier_files()]


def format_report(results: list[dict]) -> str:
    """Render the match-rate table the same way for pytest and the CLI."""
    matched = sum(1 for r in results if r["match"])
    total = len(results)
    header = (
        f"{'case':<24} {'expected':<14} {'engine':<14} "
        f"{'composite':>9} {'P(mat)':>7}  match"
    )
    lines = [
        "",
        "Materiality OS — calibration corpus (seed 42, CLI default iterations)",
        "=" * len(header),
        header,
        "-" * len(header),
    ]
    for r in results:
        lines.append(
            f"{r['case']:<24} "
            f"{_VERDICT_SHORT.get(r['expected'], r['expected']):<14} "
            f"{_VERDICT_SHORT.get(r['actual'], r['actual']):<14} "
            f"{r['composite']:>9.3f} {r['p_material']:>6.1%}  "
            f"{'OK' if r['match'] else 'MISS'}"
        )
    lines.append("-" * len(header))
    rate = (matched / total * 100) if total else 0.0
    lines.append(f"verdict match rate: {matched}/{total} ({rate:.0f}%)")
    lines.append("")
    return "\n".join(lines)


def test_calibration_corpus_report() -> None:
    """Run the corpus, print the match-rate table, and (tonight) pass.

    Non-gating: asserts only that every dossier ran. With ``GATING = True``
    it becomes the v1.1 regression gate and requires a 100% match rate.
    """
    results = run_corpus()
    print(format_report(results))

    assert results, f"no dossiers found in {CORPUS_DIR}"
    assert all(
        r["actual"] in _VERDICT_SHORT for r in results
    ), "engine returned an unrecognized verdict literal"

    if GATING:
        misses = [r["case"] for r in results if not r["match"]]
        assert not misses, f"calibration verdict mismatches: {misses}"


def main() -> None:
    print(format_report(run_corpus()))


if __name__ == "__main__":
    main()
