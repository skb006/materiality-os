"""Monte Carlo runner for FAIR loss modeling.

The simulation draws n_iterations samples from each PERT input, computes
per-iteration annualized loss (LEF * LM), then derives ALE, value-at-risk
percentiles, the percentile distribution, and a downsampled loss
exceedance curve suitable for plotting.

Determinism: a single numpy.random.Generator is constructed from the
caller-supplied seed and threaded through every sampler. Two runs with
the same seed and inputs produce bit-identical results.

No network calls — all computation is local.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np

from .inputs import FAIRInputs
from .pert import sample_pert

DEFAULT_SEED: int = 42
DEFAULT_ITERATIONS: int = 50_000

# Percentile breakpoints reported in FAIRResult.percentiles, in percent.
REPORTED_PERCENTILES: tuple[float, ...] = (5, 10, 25, 50, 75, 90, 95, 99)

# Loss-exceedance curve downsample resolution. 100 points keeps notebook
# plots crisp without bloating the dataclass.
EXCEEDANCE_CURVE_POINTS: int = 100


_ALE_VS_MIDPOINT_NOTE: str = (
    "ALE (mean expected annual loss) exceeds the deterministic mid-point "
    "anchor because the per-event loss distribution is right-skewed and the "
    "factors compound multiplicatively (Jensen's inequality). The median "
    "(P50) is the more representative 'typical year' figure; ALE captures "
    "the influence of the tail."
)


@dataclass(frozen=True)
class FAIRResult:
    """Output of a single FAIR Monte Carlo run.

    All loss values are USD per year (annualized). `samples` holds the
    full per-iteration loss array — useful for downstream sensitivity
    analysis and notebook plotting; can be dropped via `drop_samples()`
    for archival or when holding many sensitivity-run results in memory.
    `exceedance_curve` is a downsampled (loss_threshold, prob_exceeds)
    pair list for compact rendering.
    """

    ale: float
    p50: float
    var95: float
    var99: float
    percentiles: dict[float, float]
    exceedance_curve: list[tuple[float, float]]
    n_iterations: int
    seed: int
    samples: np.ndarray | None = field(repr=False)
    inputs: FAIRInputs

    def drop_samples(self) -> "FAIRResult":
        """Return a copy with `samples=None`. The scorer's sensitivity
        sweeps produce many transient results; keep the primary run's
        samples for plotting and drop the rest."""
        return replace(self, samples=None)

    def to_dict(self, include_samples: bool = False) -> dict[str, Any]:
        """JSON-serializable view. Excludes the 50k-element samples array
        by default — set include_samples=True only when persisting a full
        re-runnable record. P50 is surfaced as a top-level key so the
        memo template can show it next to ALE without dict gymnastics."""
        out: dict[str, Any] = {
            "ale": self.ale,
            "p50": self.p50,
            "var95": self.var95,
            "var99": self.var99,
            "percentiles": {str(k): v for k, v in self.percentiles.items()},
            "exceedance_curve": self.exceedance_curve,
            "n_iterations": self.n_iterations,
            "seed": self.seed,
            "inputs": self.inputs.model_dump(),
            "notes": {"ale_vs_midpoint": _ALE_VS_MIDPOINT_NOTE},
        }
        if include_samples:
            out["samples"] = (
                self.samples.tolist() if self.samples is not None else None
            )
        return out


def simulate(
    inputs: FAIRInputs,
    n_iterations: int = DEFAULT_ITERATIONS,
    seed: int = DEFAULT_SEED,
) -> FAIRResult:
    """Run a FAIR Monte Carlo simulation and return aggregate statistics.

    Per iteration:
        tef   ~ PERT(threat_event_frequency)        # events/year
        vuln  ~ PERT(vulnerability)                  # probability
        lef   = tef * vuln                           # loss events/year
        plm   ~ PERT(primary_loss_magnitude)         # USD/event
        slm   ~ PERT(secondary_loss_magnitude)       # USD/event
        loss  = lef * (plm + slm)                    # USD/year

    Aggregates: ALE = mean(loss), VaR_p = percentile(loss, p).
    """
    if n_iterations <= 0:
        raise ValueError(f"n_iterations must be positive; got {n_iterations}")

    rng = np.random.default_rng(seed)
    tef = sample_pert(inputs.threat_event_frequency, n_iterations, rng)
    vuln = sample_pert(inputs.vulnerability, n_iterations, rng)
    plm = sample_pert(inputs.primary_loss_magnitude, n_iterations, rng)
    slm = sample_pert(inputs.secondary_loss_magnitude, n_iterations, rng)

    lef = tef * vuln
    loss = lef * (plm + slm)

    ale = float(np.mean(loss))
    pct_values = np.percentile(loss, list(REPORTED_PERCENTILES))
    percentiles = {
        float(p): float(v) for p, v in zip(REPORTED_PERCENTILES, pct_values)
    }
    p50 = percentiles[50.0]
    var95 = percentiles[95.0]
    var99 = percentiles[99.0]

    exceedance_curve = _build_exceedance_curve(loss)

    return FAIRResult(
        ale=ale,
        p50=p50,
        var95=var95,
        var99=var99,
        percentiles=percentiles,
        exceedance_curve=exceedance_curve,
        n_iterations=n_iterations,
        seed=seed,
        samples=loss,
        inputs=inputs,
    )


def _build_exceedance_curve(loss: np.ndarray) -> list[tuple[float, float]]:
    """Return a downsampled loss exceedance curve.

    Each pair is (loss_threshold, P(annual_loss >= loss_threshold)),
    sorted by ascending threshold so plotting code can render a
    monotonically non-increasing survival curve directly.
    """
    sorted_loss = np.sort(loss)
    n = len(sorted_loss)
    indices = np.linspace(0, n - 1, EXCEEDANCE_CURVE_POINTS).astype(int)
    return [
        (float(sorted_loss[i]), float((n - i) / n))
        for i in indices
    ]
