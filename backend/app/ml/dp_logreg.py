"""Differentially private logistic regression using objective perturbation.

Implements Algorithm 2 of Chaudhuri, Monteleoni and Sarwate (2011), "Differentially
Private Empirical Risk Minimization". The released model weights satisfy epsilon-DP
with respect to the training rows, provided every row has an L2 norm of at most 1
and labels are in {-1, +1}. Feature ranges must come from public domain knowledge
(for example "marks are between 0 and 100"), never from the private data itself.
"""

import numpy as np
from scipy.optimize import minimize

LOGISTIC_CURVATURE = 0.25  # c: bound on the second derivative of the logistic loss


def _loss_and_grad(w: np.ndarray, X: np.ndarray, y: np.ndarray, lam: float,
                   delta: float, b: np.ndarray) -> tuple[float, np.ndarray]:
    """Perturbed regularised logistic objective and its gradient."""
    n = len(y)
    margins = y * (X @ w)
    # log(1 + exp(-m)) computed stably
    loss = np.mean(np.logaddexp(0.0, -margins))
    sigma = 0.5 * (1.0 - np.tanh(margins / 2.0))  # = 1 / (1 + exp(m))
    grad = -(X * (y * sigma)[:, None]).mean(axis=0)
    reg = 0.5 * (lam + delta) * float(w @ w)
    value = loss + reg + float(b @ w) / n
    return value, grad + (lam + delta) * w + b / n


def sample_noise_vector(dim: int, scale: float, rng: np.random.Generator) -> np.ndarray:
    """Draw b with density proportional to exp(-||b|| / scale)."""
    direction = rng.normal(size=dim)
    direction /= np.linalg.norm(direction)
    return direction * rng.gamma(shape=dim, scale=scale)


def fit_dp_logreg(X: np.ndarray, y01: np.ndarray, epsilon: float, lam: float = 0.01,
                  rng: np.random.Generator | None = None) -> np.ndarray:
    """Train an epsilon-DP logistic regression and return its weight vector."""
    if epsilon <= 0:
        raise ValueError("epsilon must be positive")
    if len(X) == 0:
        raise ValueError("training data is empty")
    if np.linalg.norm(X, axis=1).max() > 1.0 + 1e-9:
        raise ValueError("each row must have L2 norm <= 1")
    generator = rng if rng is not None else np.random.default_rng()
    n, dim = X.shape
    y = np.where(np.asarray(y01) > 0, 1.0, -1.0)
    c = LOGISTIC_CURVATURE
    eps_prime = epsilon - np.log(1 + 2 * c / (n * lam) + (c / (n * lam)) ** 2)
    if eps_prime > 0:
        delta = 0.0
    else:
        delta = c / (n * (np.exp(epsilon / 4) - 1)) - lam
        eps_prime = epsilon / 2
    b = sample_noise_vector(dim, 2.0 / eps_prime, generator)
    result = minimize(_loss_and_grad, np.zeros(dim), args=(X, y, lam, max(delta, 0.0), b),
                      jac=True, method="L-BFGS-B")
    return result.x


def fit_non_private(X: np.ndarray, y01: np.ndarray, lam: float = 0.01) -> np.ndarray:
    """Same objective without noise; used only as the utility baseline."""
    y = np.where(np.asarray(y01) > 0, 1.0, -1.0)
    b = np.zeros(X.shape[1])
    return minimize(_loss_and_grad, np.zeros(X.shape[1]), args=(X, y, lam, 0.0, b),
                    jac=True, method="L-BFGS-B").x


def predict_proba(w: np.ndarray, X: np.ndarray) -> np.ndarray:
    """Probability of the positive (at-risk) class."""
    return 1.0 / (1.0 + np.exp(-(X @ w)))
