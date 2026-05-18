"""Tests for the PERT distribution sampler."""
from __future__ import annotations

import math

import numpy as np
import pytest

from materiality_os.fair import PERTEstimate, sample_pert


def test_pert_rejects_unordered_points() -> None:
    with pytest.raises(ValueError, match="min <= most_likely <= max"):
        PERTEstimate(min=1.0, most_likely=0.5, max=2.0)


def test_pert_rejects_negative_inputs() -> None:
    with pytest.raises(Exception):
        PERTEstimate(min=-1.0, most_likely=0.5, max=1.0)


def test_pert_samples_stay_in_bounds(fixed_seed: int) -> None:
    est = PERTEstimate(min=10.0, most_likely=25.0, max=100.0)
    rng = np.random.default_rng(fixed_seed)
    samples = sample_pert(est, n=5000, rng=rng)
    assert samples.min() >= est.min - 1e-9
    assert samples.max() <= est.max + 1e-9
    assert len(samples) == 5000


def test_pert_mode_near_most_likely(fixed_seed: int) -> None:
    """Median of a high-confidence PERT should sit near most_likely."""
    est = PERTEstimate(min=0.0, most_likely=50.0, max=100.0, confidence=10.0)
    rng = np.random.default_rng(fixed_seed)
    samples = sample_pert(est, n=20000, rng=rng)
    assert abs(float(np.median(samples)) - 50.0) < 3.0


def test_pert_degenerate_when_min_equals_max(fixed_seed: int) -> None:
    est = PERTEstimate(min=5.0, most_likely=5.0, max=5.0)
    rng = np.random.default_rng(fixed_seed)
    samples = sample_pert(est, n=100, rng=rng)
    assert np.allclose(samples, 5.0)


def test_pert_deterministic_under_seed() -> None:
    est = PERTEstimate(min=0.0, most_likely=10.0, max=50.0)
    s1 = sample_pert(est, n=1000, rng=np.random.default_rng(123))
    s2 = sample_pert(est, n=1000, rng=np.random.default_rng(123))
    assert np.array_equal(s1, s2)


def test_pert_range_ratio_normal() -> None:
    est = PERTEstimate(min=2.0, most_likely=5.0, max=20.0)
    assert est.range_ratio == 10.0
    assert est.is_wide is False  # exactly at threshold, not strictly greater


def test_pert_range_ratio_wide() -> None:
    est = PERTEstimate(min=1.0, most_likely=5.0, max=25.0)
    assert est.range_ratio == 25.0
    assert est.is_wide is True


def test_pert_range_ratio_infinite_when_min_zero() -> None:
    """min == 0 is itself a signal that the lower bound is unknown — model
    it as an infinite ratio so the scorer's is_wide check always trips."""
    est = PERTEstimate(min=0.0, most_likely=5.0, max=25.0)
    assert math.isinf(est.range_ratio)
    assert est.is_wide is True
