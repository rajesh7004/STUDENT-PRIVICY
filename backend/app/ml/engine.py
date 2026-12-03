"""Preprocessing, privacy-protected training, privacy-utility sweeps and planning.

Pipeline (matches the project synopsis):
    raw records -> preprocess (clean + normalise) -> anonymise + k-anonymity
    -> differentially private model / noisy aggregates -> insights for dashboards

The model is trained only on the sanitised table, and aggregate insights are released
only through Laplace noise. Raw rows never leave `build_released_table`'s caller.
"""

import math
import re

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from ..privacy.differential_privacy import noisy_count, noisy_mean
from ..privacy.k_anonymity import anonymize
from .dp_logreg import fit_dp_logreg, fit_non_private, predict_proba

DEPARTMENTS = ("MCA", "MBA", "CSE", "ISE")  # public domain knowledge, not private data
NUMERIC_BOUNDS = {
    "avg_marks": (0.0, 100.0),
    "avg_attendance": (0.0, 100.0),
    "study_hours": (0.0, 40.0),
    "lms_logins": (0.0, 30.0),
    "assignment_pct": (0.0, 100.0),
    "age_lo": (16.0, 40.0),
    "semester": (1.0, 12.0),
}
FEATURE_NAMES = list(NUMERIC_BOUNDS) + [f"dept_{d}" for d in DEPARTMENTS] + ["bias"]
RAW_COLUMNS = ["avg_marks", "avg_attendance", "study_hours", "lms_logins", "assignment_pct", "age", "semester"]
QUASI = ["age", "gender", "pincode", "department", "semester"]


# --------------------------------------------------------------------------- preprocessing
def risk_label(frame: pd.DataFrame) -> pd.Series:
    """Academic-risk proxy: at least two of four warning conditions hold.

    The synthetic data has no real dropout outcome, so the project uses this documented
    rule as the label. Replace it with the institution's real flag when available.
    """
    warnings = ((frame["avg_marks"] < 50).astype(int) + (frame["avg_attendance"] < 65).astype(int)
                + (frame["study_hours"] < 8).astype(int) + (frame["lms_logins"] < 3).astype(int))
    return (warnings >= 2).astype(int)


def preprocess(frame: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Remove duplicates, clip impossible values, fill gaps and attach the risk label."""
    report = {"rows_in": int(len(frame))}
    clean = frame.copy()
    if "usn" in clean:
        clean = clean.drop_duplicates(subset="usn")
    report["duplicates_removed"] = report["rows_in"] - len(clean)
    clipped = filled = 0
    for column in RAW_COLUMNS:
        if column not in clean:
            clean[column] = np.nan
        clean[column] = pd.to_numeric(clean[column], errors="coerce")
        low, high = NUMERIC_BOUNDS.get(column, (-np.inf, np.inf)) if column != "age" else (16.0, 100.0)
        missing = clean[column].isna()
        filled += int(missing.sum())
        clean[column] = clean[column].fillna(clean[column].median() if not missing.all() else low)
        outside = (clean[column] < low) | (clean[column] > high)
        clipped += int(outside.sum())
        clean[column] = clean[column].clip(low, high)
    for column in ("gender", "pincode", "department"):
        if column not in clean:
            clean[column] = "unknown"
        clean[column] = clean[column].fillna("unknown").astype(str)
    clean["at_risk"] = risk_label(clean)
    report.update({"values_clipped": clipped, "missing_filled": filled, "rows_out": int(len(clean)),
                   "at_risk_rate": float(clean["at_risk"].mean()) if len(clean) else 0.0})
    return clean, report


# --------------------------------------------------------------------------- privacy layer
def _band_start(value) -> float:
    """Lower edge of a generalised band such as '18-20'; NaN when suppressed."""
    match = re.match(r"\s*(\d+)", str(value))
    return float(match.group(1)) if match else float("nan")


def build_released_table(clean: pd.DataFrame, k: int) -> tuple[pd.DataFrame, dict]:
    """Anonymise + enforce k-anonymity and return the only table the ML engine may see."""
    quasi_frame = clean[QUASI].copy()
    generalized, report = anonymize(quasi_frame, k)
    released = clean.loc[generalized.index, ["avg_marks", "avg_attendance", "study_hours",
                                             "lms_logins", "assignment_pct", "at_risk"]].copy()
    released["age_lo"] = generalized["age"].map(_band_start)
    released["semester"] = pd.to_numeric(generalized["semester"], errors="coerce")
    released["department"] = generalized["department"].astype(str)
    report["rows_released"] = int(len(released))
    report["rows_total"] = int(len(clean))
    return released, report


def view_for_evaluation(clean: pd.DataFrame) -> pd.DataFrame:
    """Same feature layout as the released table, without suppression (held-out test rows)."""
    view = clean[["avg_marks", "avg_attendance", "study_hours", "lms_logins", "assignment_pct",
                  "semester", "department", "at_risk"]].copy()
    view["age_lo"] = (clean["age"] // 3) * 3
    return view


def to_matrix(table: pd.DataFrame) -> np.ndarray:
    """Scale features to [-1, 1] with public bounds, then divide so every row has norm <= 1."""
    columns = []
    for name, (low, high) in NUMERIC_BOUNDS.items():
        values = pd.to_numeric(table[name], errors="coerce").clip(low, high)
        scaled = 2 * (values - low) / (high - low) - 1
        columns.append(scaled.fillna(0.0).to_numpy())
    for dept in DEPARTMENTS:
        columns.append(np.where(table["department"].to_numpy() == dept, 1.0, -1.0))
    columns.append(np.ones(len(table)))
    matrix = np.column_stack(columns)
    return matrix / math.sqrt(matrix.shape[1])


# --------------------------------------------------------------------------- evaluation helpers
def _split(clean: pd.DataFrame, test_fraction: float, rng: np.random.Generator):
    order = rng.permutation(len(clean))
    cut = int(len(clean) * (1 - test_fraction))
    return clean.iloc[order[:cut]], clean.iloc[order[cut:]]


def _metrics(weights: np.ndarray, X: np.ndarray, y: np.ndarray) -> dict:
    probabilities = predict_proba(weights, X)
    accuracy = float(((probabilities >= 0.5).astype(int) == y).mean())
    auc = float(roc_auc_score(y, probabilities)) if len(set(y)) > 1 else None
    return {"accuracy": accuracy, "auc": auc}


def _mean_or_none(values: list) -> float | None:
    """Average the defined values; JSON-safe when none are defined."""
    defined = [v for v in values if v is not None]
    return float(np.mean(defined)) if defined else None


def train_release(clean: pd.DataFrame, k: int, epsilon: float, seed: int | None = None,
                  test_fraction: float = 0.3) -> dict:
    """Train the DP risk model on sanitised rows and score it on held-out true rows."""
    rng = np.random.default_rng(seed)
    train_raw, test_raw = _split(clean, test_fraction, rng)
    released, privacy_report = build_released_table(train_raw, k)
    if len(released) < max(20, k):
        raise ValueError("Too few rows remain after k-anonymity; lower k or add data")
    weights = fit_dp_logreg(to_matrix(released), released["at_risk"].to_numpy(), epsilon, rng=rng)
    test_view = view_for_evaluation(test_raw)
    X_test, y_test = to_matrix(test_view), test_view["at_risk"].to_numpy()
    majority = float(max(y_test.mean(), 1 - y_test.mean())) if len(y_test) else 0.0
    return {"weights": [float(w) for w in weights], "feature_names": FEATURE_NAMES,
            "epsilon": float(epsilon), "k": int(k), "rows_used": int(len(released)),
            "privacy_report": privacy_report, "majority_accuracy": majority,
            **{f"holdout_{key}": value for key, value in _metrics(weights, X_test, y_test).items()}}


def privacy_utility_sweep(clean: pd.DataFrame, ks=(2, 5, 10), epsilons=(0.5, 1, 2, 5, 10, 25),
                          trials: int = 5, seed: int = 7, tolerance: float = 0.05,
                          test_fraction: float = 0.3) -> dict:
    """Measure model accuracy for each (k, epsilon) and pick an operating point."""
    rng = np.random.default_rng(seed)
    train_raw, test_raw = _split(clean, test_fraction, rng)
    test_view = view_for_evaluation(test_raw)
    X_test, y_test = to_matrix(test_view), test_view["at_risk"].to_numpy()
    base_view = view_for_evaluation(train_raw)
    baseline = _metrics(fit_non_private(to_matrix(base_view), base_view["at_risk"].to_numpy()), X_test, y_test)
    majority = float(max(y_test.mean(), 1 - y_test.mean()))
    points = []
    for k in ks:
        released, report = build_released_table(train_raw, k)
        if len(released) < 20:
            continue
        X_train, y_train = to_matrix(released), released["at_risk"].to_numpy()
        for epsilon in epsilons:
            runs = [_metrics(fit_dp_logreg(X_train, y_train, epsilon, rng=rng), X_test, y_test)
                    for _ in range(trials)]
            points.append({"k": k, "epsilon": float(epsilon),
                           "accuracy": float(np.mean([r["accuracy"] for r in runs])),
                           "auc": _mean_or_none([r["auc"] for r in runs]),
                           "rows_released": report["rows_released"],
                           "suppressed_pct": 100 * (1 - report["rows_released"] / max(len(train_raw), 1))})
    target = baseline["accuracy"] - tolerance
    ok = [p for p in points if p["accuracy"] >= target]
    best = min(ok, key=lambda p: (p["epsilon"], -p["k"])) if ok else None
    return {"baseline": {**baseline, "majority_accuracy": majority}, "points": points,
            "tolerance": tolerance, "recommended": best}


# --------------------------------------------------------------------------- scoring + insights
def predicted_risk(weights: list[float], clean: pd.DataFrame) -> np.ndarray:
    """Binary at-risk prediction for each row using a stored DP model."""
    view = view_for_evaluation(clean)
    return (predict_proba(np.asarray(weights), to_matrix(view)) >= 0.5).astype(int)


def feature_importance(weights: list[float]) -> list[dict]:
    """Model coefficients (post-processing of the DP release, so no extra budget)."""
    rows = [{"feature": name, "weight": float(w)} for name, w in zip(FEATURE_NAMES, weights)
            if name != "bias"]
    return sorted(rows, key=lambda row: -abs(row["weight"]))


def private_semester_insights(clean: pd.DataFrame, weights: list[float], epsilon: float,
                              rng: np.random.Generator | None = None) -> list[dict]:
    """Noisy per-semester trend and high-risk count; semesters are disjoint groups.

    Three measures share the budget (epsilon / 3 each). Because semester groups do not
    overlap, the whole release costs `epsilon` by parallel composition.
    """
    generator = rng if rng is not None else np.random.default_rng()
    part = epsilon / 3
    flagged = clean.assign(pred=predicted_risk(weights, clean)) if len(clean) else clean.assign(pred=[])
    rows = []
    for semester, group in flagged.groupby("semester"):
        rows.append({
            "semester": int(semester),
            "avg_marks": noisy_mean(group["avg_marks"].tolist(), part, (0, 100), rng=generator),
            "avg_attendance": noisy_mean(group["avg_attendance"].tolist(), part, (0, 100), rng=generator),
            "high_risk": round(noisy_count(int(group["pred"].sum()), part, rng=generator)),
        })
    return rows


def resource_plan(semester_rows: list[dict], section_size: int = 25,
                  counselling_hours_per_student: float = 1.5) -> list[dict]:
    """Turn noisy high-risk counts into remedial capacity (pure post-processing)."""
    return [{"semester": row["semester"], "high_risk": row["high_risk"],
             "remedial_sections": math.ceil(row["high_risk"] / section_size) if row["high_risk"] else 0,
             "counselling_hours": round(row["high_risk"] * counselling_hours_per_student, 1)}
            for row in semester_rows]
