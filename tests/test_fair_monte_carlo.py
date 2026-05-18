"""Tests for the FAIR Monte Carlo runner."""
from __future__ import annotations

import math

import numpy as np
import pytest

from materiality_os.fair import (
    DEFAULT_ITERATIONS,
    EXCEEDANCE_CURVE_POINTS,
    FAIRInputs,
    PERTEstimate,
    simulate,
)


@pytest.fixture
def sample_inputs() -> FAIRInputs:
    """A realistic mid-cap-public-company ransomware exposure profile.

    Number sourcing for the demo (these are illustrative, not gospel):
      - TEF range derived from public ransomware-attempt frequency
        estimates for industrials in the $1-5B revenue band.
      - Vulnerability midpoint reflects "moderate" control maturity.
      - PLM/SLM ranges loosely anchored to IBM Cost of a Data Breach 2024
        industrial-sector medians.
    """
    return FAIRInputs(
        threat_event_frequency=PERTEstimate(min=2.0, most_likely=6.0, max=15.0),
        vulnerability=PERTEstimate(min=0.05, most_likely=0.15, max=0.40),
        primary_loss_magnitude=PERTEstimate(
            min=500_000.0, most_likely=2_500_000.0, max=12_000_000.0
        ),
        secondary_loss_magnitude=PERTEstimate(
            min=1_000_000.0, most_likely=5_000_000.0, max=25_000_000.0
        ),
        notes="Illustrative test profile.",
    )


def test_vulnerability_must_be_probability() -> None:
    with pytest.raises(ValueError, match="probability"):
        FAIRInputs(
            threat_event_frequency=PERTEstimate(min=0, most_likely=1, max=2),
            vulnerability=PERTEstimate(min=0.5, most_likely=1.2, max=1.5),
            primary_loss_magnitude=PERTEstimate(min=0, most_likely=1, max=2),
            secondary_loss_magnitude=PERTEstimate(min=0, most_likely=1, max=2),
        )


def test_simulate_is_deterministic(sample_inputs: FAIRInputs, fixed_seed: int) -> None:
    r1 = simulate(sample_inputs, n_iterations=10_000, seed=fixed_seed)
    r2 = simulate(sample_inputs, n_iterations=10_000, seed=fixed_seed)
    assert r1.ale == r2.ale
    assert r1.var95 == r2.var95
    assert r1.var99 == r2.var99
    assert np.array_equal(r1.samples, r2.samples)


def test_simulate_default_iterations(sample_inputs: FAIRInputs, fixed_seed: int) -> None:
    result = simulate(sample_inputs, seed=fixed_seed)
    assert result.n_iterations == DEFAULT_ITERATIONS
    assert len(result.samples) == DEFAULT_ITERATIONS


def test_percentiles_are_monotonic(sample_inputs: FAIRInputs, fixed_seed: int) -> None:
    result = simulate(sample_inputs, seed=fixed_seed)
    keys = sorted(result.percentiles.keys())
    values = [result.percentiles[k] for k in keys]
    for prev, curr in zip(values, values[1:]):
        assert curr >= prev, f"non-monotonic at percentile transition: {prev} -> {curr}"


def test_ale_within_two_orders_of_magnitude_of_midpoint(
    sample_inputs: FAIRInputs, fixed_seed: int
) -> None:
    """ALE sanity anchor — should sit within 2 OoM of the deterministic
    mid-point product. Wider band would indicate either pathological
    inputs or a bug in the sampler chain."""
    midpoint = sample_inputs.midpoint_ale()
    result = simulate(sample_inputs, seed=fixed_seed)
    log_diff = abs(math.log10(result.ale) - math.log10(midpoint))
    assert log_diff < 2.0, (
        f"ALE {result.ale:,.0f} is more than 2 orders of magnitude from "
        f"midpoint {midpoint:,.0f} (log-diff = {log_diff:.2f})"
    )


def test_var_ordering(sample_inputs: FAIRInputs, fixed_seed: int) -> None:
    result = simulate(sample_inputs, seed=fixed_seed)
    assert result.var95 <= result.var99
    assert result.ale <= result.var99  # rare for fat-tailed loss dists


def test_exceedance_curve_shape(sample_inputs: FAIRInputs, fixed_seed: int) -> None:
    result = simulate(sample_inputs, seed=fixed_seed)
    assert len(result.exceedance_curve) == EXCEEDANCE_CURVE_POINTS
    thresholds = [t for t, _ in result.exceedance_curve]
    probs = [p for _, p in result.exceedance_curve]
    # Threshold axis monotonically non-decreasing.
    assert thresholds == sorted(thresholds)
    # Survival prob monotonically non-increasing.
    for prev, curr in zip(probs, probs[1:]):
        assert curr <= prev + 1e-9
    # Bounded in [0, 1].
    assert all(0.0 <= p <= 1.0 for p in probs)


def test_n_iterations_must_be_positive(sample_inputs: FAIRInputs) -> None:
    with pytest.raises(ValueError, match="positive"):
        simulate(sample_inputs, n_iterations=0)


def test_result_to_dict_excludes_samples_by_default(
    sample_inputs: FAIRInputs, fixed_seed: int
) -> None:
    result = simulate(sample_inputs, n_iterations=500, seed=fixed_seed)
    out = result.to_dict()
    assert "samples" not in out
    assert out["ale"] == result.ale
    assert out["inputs"]["vulnerability"]["most_likely"] == 0.15

    out_full = result.to_dict(include_samples=True)
    assert len(out_full["samples"]) == 500


def test_result_surfaces_p50_top_level(
    sample_inputs: FAIRInputs, fixed_seed: int
) -> None:
    """P50 must be a first-class attribute and a top-level dict key — the
    memo template renders it next to ALE without dict spelunking."""
    result = simulate(sample_inputs, seed=fixed_seed)
    assert result.p50 == result.percentiles[50.0]
    out = result.to_dict()
    assert out["p50"] == result.p50
    # ALE is typically larger than P50 on right-skewed loss distributions.
    assert result.ale >= result.p50


def test_result_to_dict_includes_ale_vs_midpoint_note(
    sample_inputs: FAIRInputs, fixed_seed: int
) -> None:
    out = simulate(sample_inputs, seed=fixed_seed).to_dict()
    note = out["notes"]["ale_vs_midpoint"]
    assert "right-skewed" in note
    assert "P50" in note


def test_drop_samples_returns_new_result(
    sample_inputs: FAIRInputs, fixed_seed: int
) -> None:
    result = simulate(sample_inputs, n_iterations=1_000, seed=fixed_seed)
    archived = result.drop_samples()

    # Original is untouched (frozen dataclass guarantee).
    assert result.samples is not None
    assert len(result.samples) == 1_000

    # Archived copy has samples dropped, everything else equal.
    assert archived.samples is None
    assert archived.ale == result.ale
    assert archived.p50 == result.p50
    assert archived.var95 == result.var95
    assert archived.var99 == result.var99
    assert archived.percentiles == result.percentiles
    assert archived.exceedance_curve == result.exceedance_curve
    assert archived.inputs == result.inputs

    # Archived result still serializes cleanly.
    out = archived.to_dict(include_samples=True)
    assert out["samples"] is None
    assert out["ale"] == result.ale
