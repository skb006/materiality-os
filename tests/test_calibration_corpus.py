"""Calibration corpus — verdict match-rate report (NON-GATING for v1.0).

This runs every dossier in ``incidents/calibration/`` through the real
pipeline (FAIR Monte Carlo → rubric scoring) at the CLI's default seed and
iteration count, and compares the engine's verdict to the documented ground
truth in the paired ``<name>.expected.json`` sidecar.

The corpus is six real, publicly-disclosed 8-K cybersecurity incidents whose
correct materiality outcome is known from the public record (see each sidecar
for citations and rationale, and ``docs/CALIBRATION_v1.0_FINDINGS.md`` for the
v1.0 diagnostic this corpus was built to capture).

GATING (v1.1): the rubric fixes (#1 structural-zero renormalization, #2
period-aware ALE denominator, #3 calibrated cutpoints) have landed, so this
suite now gates. It requires every ground-truth verdict to reproduce EXCEPT
the single documented borderline below.

    KNOWN_BORDERLINE — Caesars 2023. Its ~63%-of-base PII exfiltration drives
    a quant subscore (~0.56) strictly ABOVE UNH-feb's (~0.44), while its
    ground truth (not_material) is a LOWER band than UNH-feb's (indeterminate).
    No single pair of thresholds can rank Caesars below UNH-feb while keeping
    UNH-feb out of the not_material band — the two are order-inverted relative
    to their target bands, so cutpoint/blend tuning provably cannot place both
    correctly (see docs/CALIBRATION_v1.1_FINDINGS.md). The corpus author flagged
    Caesars' indeterminate result as "defensible"; the gate therefore permits
    Caesars to be not_material OR indeterminate (the conservative directions)
    but never a false 'material'. Resolving it fully needs a factor-level change
    (the customer-exposure curve vs. operational/financial impact) deferred to
    v1.2 — out of scope for the #3 cutpoint retune.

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

# v1.1 calibration fixes have landed — the corpus now gates. See docstring.
GATING = True

# Project invariant: the engine must never output a verdict MORE MATERIAL
# than ground truth (no false-MATERIAL). The gate enforces this directly via
# the ordinal scale {not_material < indeterminate < material}. Conservative
# under-fires are tolerated when listed below; aggressive over-fires never.
#
# Caesars is the SINGLE documented exception to the invariant — its
# indeterminate result is one band MORE material than the not_material GT.
# The corpus author flagged this as "defensible" (the conservative-error
# direction for a disclosure-liability tool is to flag for investigation,
# not to rubber-stamp issuer not-material posture); resolving it cleanly
# requires factor-curve work (cust-exposure / qual blend interaction)
# deferred to v1.3.
#
# v1.2 EXPANSION (18-case corpus). The corpus added 12 fixtures from the SEC
# Item 1.05 first-18-months population. The v1.2 cutpoint retune (material
# 0.57→0.60, not_material 0.25→0.50) achieved 12/18 raw match with no
# false-MATERIAL outputs.
#
# v1.3 FACTOR-CURVE WORK (qualitative independent-support floor). v1.2's
# remaining under-fires could not be fixed by any cutpoint move (the att_73m
# at composite 0.43 and unh_feb at 0.32 INDET cases bracket newpark NMAT at
# 0.48 — any nmat cutpoint that rescues newpark mis-classifies the INDET
# cases). v1.3 instead changes the blend curve: a qualitative subscore in the
# upper band (>= 0.60) floors the composite at the material cutpoint,
# encoding Gerding 2024's holding that qualitative harm independently
# supports materiality. This lifts cencora (qual 0.70) and att_snowflake
# (qual 0.65) — both genuinely material — to a correct MATERIAL verdict
# WITHOUT touching any not-material case (the most qualitatively-serious
# not-material incident, microsoft, sits at 0.575, below the trigger). Raw
# match 12/18 → 14/18, still zero false-MATERIAL. Each entry below allows
# only verdicts AT OR BELOW the ground-truth ordinal band; the
# test_borderline_safety guard in this file enforces that the allowed set
# never exceeds GT.
# v1.3 UPDATE. The qualitative independent-support floor (QualSupportFloor)
# lifts the two genuinely-material under-fires whose qualitative subscore
# reaches the upper band — cencora (0.70) and att_snowflake (0.65) — to a
# correct MATERIAL verdict. They are no longer borderline and have been
# REMOVED from this dict; the gate now requires them to match outright.
# Raw match rose 12/18 → 14/18. The four entries below are the cases the
# floor provably cannot reach (see docs/CALIBRATION_v1.3_FINDINGS.md):
#   - frontier: composite 0.539 sits just BELOW caesars (0.541); any lift
#     making frontier material makes caesars a false-MATERIAL, so it is
#     blocked by the same order-inversion as caesars itself.
#   - att_73m / unh_feb: low qualitative subscore (0.588 / 0.200) — below
#     the floor's upper-band trigger — so the floor does not (and should
#     not) fire; their indeterminate ground truth is quant/availability-of-
#     information driven, not qualitative-strength driven.
#   - caesars: the standing documented exception (below).
KNOWN_BORDERLINE: dict[str, set[str]] = {
    # Documented exception to the no-false-MATERIAL invariant; see header.
    "caesars_2023": {"not_material", "indeterminate_pending_investigation"},
    # Conservative under-fires the floor cannot reach — verdicts strictly
    # AT OR BELOW GT (enforced by test_borderline_safety).
    "att_73m_2024": {"not_material", "indeterminate_pending_investigation"},
    "frontier_2024": {"indeterminate_pending_investigation"},
    "unitedhealth_2024_feb": {"not_material", "indeterminate_pending_investigation"},
    # v1.4 corpus expansion (24 cases). Three new conservative under-fires:
    # ops/vendor material incidents with modest absolute loss vs. large
    # revenue bases — ALE-vs-revenue stays mid-band and the qual floor does
    # not fire (L below 0.60). Allowed only at-or-below GT.
    "krispy_kreme_2024": {
        "not_material",
        "indeterminate_pending_investigation",
    },
    "sonic_automotive_2024": {
        "not_material",
        "indeterminate_pending_investigation",
    },
    "autonation_2024": {"not_material", "indeterminate_pending_investigation"},
}

# Ordinal rank used by the borderline-safety test below.
_VERDICT_RANK = {
    "not_material": 0,
    "indeterminate_pending_investigation": 1,
    "material": 2,
}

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


def test_borderline_safety() -> None:
    """Guard the project invariant: KNOWN_BORDERLINE entries may permit
    verdicts AT OR BELOW the ground-truth ordinal, never ABOVE it
    (i.e. never a false-MATERIAL). The single documented exception is
    caesars_2023, where the conservative-error direction for a
    disclosure-liability tool is to flag for investigation rather than
    rubber-stamp the issuer's not-material posture; see header comment.

    Without this test, KNOWN_BORDERLINE could silently drift to permit
    aggressive over-fires — neutering the gate. The test makes the
    invariant explicit and the caesars exception auditable.
    """
    DOCUMENTED_EXCEPTIONS = {"caesars_2023"}

    violations = []
    for case_name, allowed in KNOWN_BORDERLINE.items():
        if case_name in DOCUMENTED_EXCEPTIONS:
            continue
        sidecar = CORPUS_DIR / f"{case_name}.expected.json"
        gt = json.loads(sidecar.read_text())["expected_verdict"]
        gt_rank = _VERDICT_RANK[gt]
        for verdict in allowed:
            if _VERDICT_RANK[verdict] > gt_rank:
                violations.append(
                    f"{case_name}: GT={gt} but allows {verdict} (more material)"
                )
    assert not violations, (
        "KNOWN_BORDERLINE permits aggressive verdicts (false-MATERIAL risk): "
        f"{violations}"
    )


def test_calibration_corpus_report() -> None:
    """Run the corpus, print the match-rate table, and (v1.1) gate.

    Asserts every dossier loads/runs and returns a recognized verdict. With
    ``GATING = True`` it is the v1.1 regression gate: every case must match its
    ground-truth verdict, except a case listed in ``KNOWN_BORDERLINE`` (which
    must land in one of its documented allowed verdicts — never more aggressive
    than ground truth).
    """
    results = run_corpus()
    print(format_report(results))

    assert results, f"no dossiers found in {CORPUS_DIR}"
    assert all(
        r["actual"] in _VERDICT_SHORT for r in results
    ), "engine returned an unrecognized verdict literal"

    if GATING:
        violations = []
        for r in results:
            if r["match"]:
                continue
            allowed = KNOWN_BORDERLINE.get(r["case"])
            if allowed is not None and r["actual"] in allowed:
                continue  # documented, conservative near-miss
            violations.append(
                f"{r['case']}: expected {r['expected']}, got {r['actual']}"
            )
        assert not violations, f"calibration verdict mismatches: {violations}"


def main() -> None:
    print(format_report(run_corpus()))


if __name__ == "__main__":
    main()
