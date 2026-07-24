"""Tests for the materiality determination orchestrator.

The scenario-band tests (A → material, B → not_material, C → indeterminate)
are the load-bearing end-to-end check: they pin both the rubric weights
and the score curves to a coherent outcome on three contrasting fact
patterns.
"""
from __future__ import annotations

import pytest

from materiality_os.fair import FAIRInputs, PERTEstimate, simulate
from materiality_os.materiality import (
    DEFAULT_RUBRIC_CONFIG,
    DEFAULT_THRESHOLDS,
    Determination,
    GerdingFactor,
    MaterialityInputs,
    MaterialityScore,
    QualitativeFactor,
    QualitativeFactors,
    RUBRIC_NAME,
    WeightSensitivityRow,
    score_materiality,
)


# --- End-to-end shape / invariants ----------------------------------------
def test_scenario_a_runs_end_to_end(scenario_a_inputs, scenario_a_fair_result) -> None:
    det = score_materiality(scenario_a_inputs, scenario_a_fair_result)
    assert isinstance(det, Determination)
    assert isinstance(det.score, MaterialityScore)
    assert det.score.rubric_name == RUBRIC_NAME


def test_determination_probability_mass_sums_to_one(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    det = score_materiality(scenario_a_inputs, scenario_a_fair_result)
    total = det.p_material_mc + det.p_not_material_mc + det.p_indeterminate_mc
    assert abs(total - 1.0) < 1e-9


def test_composite_p5_p95_ordered(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    det = score_materiality(scenario_a_inputs, scenario_a_fair_result)
    p5, p95 = det.composite_score_mc_p5_p95
    assert p5 <= p95


def test_weight_sensitivity_has_sixteen_rows(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    """8 sub-weights × 2 directions = 16 rows."""
    det = score_materiality(scenario_a_inputs, scenario_a_fair_result)
    assert len(det.weight_sensitivity_rows) == 16
    assert all(isinstance(r, WeightSensitivityRow) for r in det.weight_sensitivity_rows)


def test_weight_sensitivity_covers_each_weight_in_both_directions(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    det = score_materiality(scenario_a_inputs, scenario_a_fair_result)
    seen = {(r.weight_name, r.direction) for r in det.weight_sensitivity_rows}
    expected_weights = (
        {f"quant:{n}" for n in (
            "ale_vs_revenue", "regulatory_fine_exposure",
            "customer_count_exposed", "business_interruption_days",
        )}
        | {f"qual:{f.value}" for f in GerdingFactor}
    )
    expected = {(w, d) for w in expected_weights for d in ("+20%", "-20%")}
    assert seen == expected


def test_score_materiality_requires_samples(scenario_a_inputs, scenario_a_fair_result) -> None:
    archived = scenario_a_fair_result.drop_samples()
    with pytest.raises(ValueError, match="samples is None"):
        score_materiality(scenario_a_inputs, archived)


def test_score_materiality_is_deterministic(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    d1 = score_materiality(scenario_a_inputs, scenario_a_fair_result)
    d2 = score_materiality(scenario_a_inputs, scenario_a_fair_result)
    assert d1.score.composite == d2.score.composite
    assert d1.p_material_mc == d2.p_material_mc
    assert d1.composite_score_mc_p5_p95 == d2.composite_score_mc_p5_p95


def test_regulatory_limb_is_deterministic_under_fair_seed(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    """Regulatory PERT sampling must follow fair_seed + 1, not process
    hash() — identical FAIR seed ⇒ bit-identical regulatory score arrays."""
    from materiality_os.materiality.determination import (
        _build_quant_component_arrays,
    )

    loss = scenario_a_fair_result.samples
    n = scenario_a_fair_result.n_iterations
    seed = scenario_a_fair_result.seed
    a = _build_quant_component_arrays(
        loss, n, scenario_a_inputs, fair_seed=seed
    )
    b = _build_quant_component_arrays(
        loss, n, scenario_a_inputs, fair_seed=seed
    )
    assert (a["regulatory_fine_exposure"] == b["regulatory_fine_exposure"]).all()
    # A different seed must change the regulatory limb (otherwise the seed
    # is not threaded through).
    c = _build_quant_component_arrays(
        loss, n, scenario_a_inputs, fair_seed=seed + 99
    )
    assert not (
        a["regulatory_fine_exposure"] == c["regulatory_fine_exposure"]
    ).all()


# --- Scenario verdict bands -----------------------------------------------
def test_scenario_a_verdict_is_material(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    det = score_materiality(scenario_a_inputs, scenario_a_fair_result)
    assert det.verdict == "material"
    assert det.score.composite >= DEFAULT_THRESHOLDS.material


def test_scenario_b_verdict_is_not_material(
    scenario_b_inputs, scenario_b_fair_result
) -> None:
    det = score_materiality(scenario_b_inputs, scenario_b_fair_result)
    assert det.verdict == "not_material"
    assert det.score.composite <= DEFAULT_THRESHOLDS.not_material


def test_scenario_c_verdict_is_indeterminate(
    scenario_c_inputs, scenario_c_fair_result
) -> None:
    det = score_materiality(scenario_c_inputs, scenario_c_fair_result)
    assert det.verdict == "indeterminate_pending_investigation"
    not_mat = DEFAULT_THRESHOLDS.not_material
    mat = DEFAULT_THRESHOLDS.material
    assert not_mat < det.score.composite < mat


# --- Qualitative confidence aggregation -----------------------------------
def _make_inputs_with_qual_confidences(
    confidences: dict[GerdingFactor, str],
    *,
    base_inputs: MaterialityInputs,
) -> MaterialityInputs:
    """Rebuild the qualitative side of a MaterialityInputs with the
    supplied per-factor confidence labels; keep everything else the same."""
    new_factors = {
        f: QualitativeFactor(
            severity=base_inputs.qualitative.factors[f].severity,
            evidence_notes=base_inputs.qualitative.factors[f].evidence_notes,
            confidence=confidences[f],  # type: ignore[arg-type]
        )
        for f in GerdingFactor
    }
    return MaterialityInputs(
        incident=base_inputs.incident,
        qualitative=QualitativeFactors(factors=new_factors),
        regulatory_exposure=base_inputs.regulatory_exposure,
        user_role=base_inputs.user_role,
    )


def test_qual_confidence_all_high(scenario_a_inputs, scenario_a_fair_result) -> None:
    inputs = _make_inputs_with_qual_confidences(
        {f: "high" for f in GerdingFactor}, base_inputs=scenario_a_inputs
    )
    det = score_materiality(inputs, scenario_a_fair_result)
    assert det.qual_subscore_confidence == "high"
    assert det.factors_driving_low_confidence == ()


def test_qual_confidence_mixed_high_and_medium_is_medium(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    inputs = _make_inputs_with_qual_confidences(
        {
            GerdingFactor.REPUTATION: "high",
            GerdingFactor.CUSTOMER_VENDOR_RELATIONSHIPS: "medium",
            GerdingFactor.COMPETITIVENESS: "high",
            GerdingFactor.LITIGATION_REGULATORY: "medium",
        },
        base_inputs=scenario_a_inputs,
    )
    det = score_materiality(inputs, scenario_a_fair_result)
    assert det.qual_subscore_confidence == "medium"
    assert det.factors_driving_low_confidence == ()


def test_qual_confidence_any_low_aggregates_to_low(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    inputs = _make_inputs_with_qual_confidences(
        {
            GerdingFactor.REPUTATION: "high",
            GerdingFactor.CUSTOMER_VENDOR_RELATIONSHIPS: "high",
            GerdingFactor.COMPETITIVENESS: "low",  # single low
            GerdingFactor.LITIGATION_REGULATORY: "high",
        },
        base_inputs=scenario_a_inputs,
    )
    det = score_materiality(inputs, scenario_a_fair_result)
    assert det.qual_subscore_confidence == "low"
    assert det.factors_driving_low_confidence == (GerdingFactor.COMPETITIVENESS,)


def test_qual_confidence_multiple_low_in_canonical_order(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    """factors_driving_low_confidence must be in canonical Gerding order
    (definition order on GerdingFactor) regardless of input dict order."""
    inputs = _make_inputs_with_qual_confidences(
        {
            GerdingFactor.REPUTATION: "low",
            GerdingFactor.CUSTOMER_VENDOR_RELATIONSHIPS: "high",
            GerdingFactor.COMPETITIVENESS: "low",
            GerdingFactor.LITIGATION_REGULATORY: "low",
        },
        base_inputs=scenario_a_inputs,
    )
    det = score_materiality(inputs, scenario_a_fair_result)
    assert det.qual_subscore_confidence == "low"
    # Canonical Gerding order: REPUTATION, CUSTOMER_VENDOR, COMPETITIVENESS, LITIGATION
    assert det.factors_driving_low_confidence == (
        GerdingFactor.REPUTATION,
        GerdingFactor.COMPETITIVENESS,
        GerdingFactor.LITIGATION_REGULATORY,
    )


def test_scenario_c_surfaces_low_confidence_factor(
    scenario_c_inputs, scenario_c_fair_result
) -> None:
    """Scenario C's litigation_regulatory factor was flagged 'low' due to
    forensic uncertainty — must appear in factors_driving_low_confidence."""
    det = score_materiality(scenario_c_inputs, scenario_c_fair_result)
    assert det.qual_subscore_confidence == "low"
    assert GerdingFactor.LITIGATION_REGULATORY in det.factors_driving_low_confidence


# --- RubricConfig override behavior ---------------------------------------
def test_rubric_config_override_changes_composite(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    """Skewing the blend toward quant should move the composite (since
    the two subscores differ); a sanity check that the config field is
    actually wired through rather than ignored."""
    from materiality_os.materiality import RubricConfig
    base = score_materiality(scenario_a_inputs, scenario_a_fair_result)
    quant_heavy = score_materiality(
        scenario_a_inputs,
        scenario_a_fair_result,
        rubric_config=RubricConfig(w_q=0.8, w_l=0.2),
    )
    assert base.score.composite != quant_heavy.score.composite


# --- Qualitative independent-support floor (v1.3) -------------------------
import json
from pathlib import Path

from materiality_os.materiality import (
    DEFAULT_THRESHOLDS,
    QualSupportFloor,
)

_CORPUS = Path(__file__).resolve().parents[1] / "incidents" / "calibration"


def _load_corpus_determination(stem: str, floor: QualSupportFloor | None = None):
    """Score a committed calibration dossier through the real pipeline."""
    from materiality_os.cli import IncidentDossier

    dossier = IncidentDossier.model_validate(
        json.loads((_CORPUS / f"{stem}.json").read_text())
    )
    fair = simulate(dossier.fair_inputs, seed=42)
    kwargs = {} if floor is None else {"qual_support_floor": floor}
    return score_materiality(dossier.materiality_inputs, fair, **kwargs)


def test_floor_lifts_strong_qual_low_quant_case_to_material() -> None:
    """cencora: genuinely material on qualitative grounds (active
    litigation/regulatory + relationship harm) but a modest direct loss.
    The floor must carry it to MATERIAL and flag itself as binding."""
    det = _load_corpus_determination("cencora_2024")
    assert det.score.qual_subscore >= 0.60  # upper band — triggers the floor
    assert det.verdict == "material"
    assert det.score.qual_support_floor_applied is True
    # Binding floor pins the headline composite at the floor value.
    assert det.score.composite == pytest.approx(0.62, abs=1e-9)


def test_floor_disabled_reverts_to_blend_verdict() -> None:
    """With the floor disabled, the same case falls back to the linear
    blend — proving the floor (not a cutpoint move) is what changes the
    verdict. cencora's blend lands below the not_material cutpoint."""
    det = _load_corpus_determination(
        "cencora_2024", floor=QualSupportFloor(floor=0.0)
    )
    assert det.verdict == "not_material"
    assert det.score.qual_support_floor_applied is False


def test_floor_not_binding_when_blend_already_above_it(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    """Scenario A is material on BOTH axes — its linear blend (~0.85)
    already clears the floor, so the floor is present but not binding and
    must not be flagged as applied."""
    det = score_materiality(scenario_a_inputs, scenario_a_fair_result)
    assert det.score.qual_subscore >= 0.60  # would trigger the floor
    assert det.verdict == "material"
    assert det.score.composite > 0.62  # blend, not the floor value
    assert det.score.qual_support_floor_applied is False


def test_floor_below_material_cutpoint_is_rejected(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    """A floor that cannot reach the material cutpoint is a misconfiguration
    and must fail loud rather than silently under-floor."""
    with pytest.raises(ValueError, match="must be >= thresholds.material"):
        score_materiality(
            scenario_a_inputs,
            scenario_a_fair_result,
            qual_support_floor=QualSupportFloor(
                floor=DEFAULT_THRESHOLDS.material - 0.05
            ),
        )


def test_ops_floor_lifts_zero_pii_ops_material_case() -> None:
    """Krispy Kreme: zero-PII multi-week BI Item 1.05. Ops floor must
    carry it to MATERIAL and flag itself as binding."""
    det = _load_corpus_determination("krispy_kreme_2024")
    assert det.score.ops_support_floor_applied is True
    assert det.verdict == "material"
    assert det.score.composite == pytest.approx(0.62, abs=1e-9)


def test_ops_floor_material_floor_below_cutpoint_rejected(
    scenario_a_inputs, scenario_a_fair_result
) -> None:
    from materiality_os.materiality import OpsSupportFloor

    with pytest.raises(ValueError, match="ops_support_floor.material_floor"):
        score_materiality(
            scenario_a_inputs,
            scenario_a_fair_result,
            ops_support_floor=OpsSupportFloor(
                material_floor=DEFAULT_THRESHOLDS.material - 0.05
            ),
        )
