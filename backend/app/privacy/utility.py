"""Privacy-utility measurements for administrator comparison charts."""

import numpy as np

from .differential_privacy import noisy_mean

EPSILONS = (0.1, 0.5, 1, 2, 5, 10)


def utility_curve(values: list[float], seed: int = 42) -> list[dict]:
    """Compare the true bounded mean with a repeatable noisy estimate per epsilon."""
    truth = sum(values) / len(values) if values else 0.0
    curve = []
    for epsilon in EPSILONS:
        generator = np.random.default_rng(seed)
        estimate = noisy_mean(values, epsilon, rng=generator)
        error = abs(truth - estimate)
        curve.append({"epsilon": epsilon, "truth": truth, "protected": estimate,
                      "mae": error, "deviation_pct": error / max(abs(truth), 1e-9) * 100})
    return curve


def private_utility_curve(values: list[float], max_epsilon: float,
                          baseline_epsilon: float, seed: int = 91) -> tuple[list[dict], float]:
    """Build a DP-only comparison curve and return its composed budget cost."""
    epsilons = [value for value in EPSILONS if value <= max_epsilon]
    if not epsilons:
        epsilons = [max_epsilon]
    baseline_epsilon = min(baseline_epsilon, max_epsilon)
    baseline = noisy_mean(values, baseline_epsilon, rng=np.random.default_rng(seed))
    points = []
    for index, epsilon in enumerate(epsilons):
        protected = noisy_mean(values, epsilon, rng=np.random.default_rng(seed + index + 1))
        error = abs(baseline - protected)
        points.append({"epsilon": epsilon, "baseline": baseline, "protected": protected,
                       "mae": error, "deviation_pct": error / max(abs(baseline), 1e-9) * 100,
                       "noisy": True})
    return points, baseline_epsilon + sum(epsilons)
