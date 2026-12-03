"""Laplace mechanism primitives for bounded university aggregates."""

from collections.abc import Sequence

import numpy as np


def laplace_noise(value: float, sensitivity: float, epsilon: float,
                  low: float | None = None, high: float | None = None,
                  rng: np.random.Generator | None = None) -> float:
    """Add Laplace noise calibrated to sensitivity over epsilon."""
    if epsilon <= 0 or sensitivity < 0:
        raise ValueError("epsilon must be positive and sensitivity non-negative")
    generator = rng if rng is not None else np.random.default_rng()
    result = float(value) + float(generator.laplace(0, sensitivity / epsilon))
    if low is not None:
        result = max(low, result)
    if high is not None:
        result = min(high, result)
    return result


def noisy_count(count: int, epsilon: float,
                rng: np.random.Generator | None = None) -> float:
    """Return a nonnegative noisy count for a unit-sensitivity query."""
    return laplace_noise(count, 1, epsilon, low=0, rng=rng)


def noisy_sum(total: float, sensitivity: float, epsilon: float,
              rng: np.random.Generator | None = None) -> float:
    """Return a noisy sum with caller-supplied contribution bounds."""
    return laplace_noise(total, sensitivity, epsilon, rng=rng)


def noisy_mean(values: Sequence[float], epsilon: float,
               bounds: tuple[float, float] = (0, 100),
               rng: np.random.Generator | None = None) -> float:
    """Estimate a bounded mean with separately noised sum and count."""
    if not values:
        return 0.0
    lower, upper = bounds
    if lower >= upper:
        raise ValueError("mean bounds must be increasing")
    generator = rng if rng is not None else np.random.default_rng()
    bounded = [max(lower, min(upper, float(value))) for value in values]
    noisy_total = laplace_noise(sum(bounded), upper - lower, epsilon / 2, rng=generator)
    noisy_size = laplace_noise(len(bounded), 1, epsilon / 2, low=1, rng=generator)
    return max(lower, min(upper, noisy_total / noisy_size))


def noisy_histogram(values: Sequence[float], bins: Sequence[float], epsilon: float,
                    rng: np.random.Generator | None = None) -> list[dict]:
    """Return a clamped histogram with Laplace noise on each bin count."""
    if epsilon <= 0:
        raise ValueError("epsilon must be positive")
    counts, edges = np.histogram(values, bins=bins)
    generator = rng if rng is not None else np.random.default_rng()
    scale = max(len(counts), 1) / epsilon
    return [{"bin": f"{edges[i]:.0f}-{edges[i + 1]:.0f}",
             "count": max(0.0, float(counts[i] + generator.laplace(0, scale)))}
            for i in range(len(counts))]
