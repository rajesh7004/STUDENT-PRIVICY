import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
import pytest
from app.ml import engine
from app.ml.dp_logreg import fit_dp_logreg, fit_non_private


def make_frame(n: int = 300, seed: int = 27) -> pd.DataFrame:
    """Synthetic university records with correlated academics and LMS engagement."""
    rng = np.random.default_rng(seed)
    marks = np.clip(rng.uniform(25, 100, n) * 0.5 + rng.uniform(25, 100, n) * 0.5, 0, 100)
    att = np.clip(rng.uniform(45, 100, n) * 0.5 + rng.uniform(45, 100, n) * 0.5, 0, 100)
    return pd.DataFrame({
        "usn": [f"U{i}" for i in range(n)], "gender": rng.choice(["F", "M"], n),
        "age": rng.integers(18, 27, n), "department": [engine.DEPARTMENTS[i % 4] for i in range(n)],
        "semester": rng.integers(1, 7, n), "pincode": [str(560000 + int(x)) for x in rng.integers(0, 300, n)],
        "avg_marks": marks, "avg_attendance": att,
        "study_hours": np.clip(6 + (marks - 45) * 0.12 + rng.normal(0, 3, n), 0, 40),
        "lms_logins": np.clip(2 + (att - 45) * 0.12 + rng.normal(0, 2, n), 0, 30),
        "assignment_pct": np.clip(marks + rng.normal(0, 10, n), 0, 100)})


def test_preprocess_cleans_duplicates_missing_and_out_of_range() -> None:
    """Cleaning removes duplicates, clips impossible values and fills gaps."""
    frame = make_frame(50)
    frame = pd.concat([frame, frame.iloc[[0]]])
    frame.loc[frame.index[1], "avg_marks"] = 250
    frame.loc[frame.index[2], "study_hours"] = np.nan
    clean, report = engine.preprocess(frame)
    assert report["duplicates_removed"] == 1 and report["values_clipped"] >= 1
    assert report["missing_filled"] >= 1
    assert clean["avg_marks"].max() <= 100 and clean["study_hours"].notna().all()
    assert set(clean["at_risk"].unique()) <= {0, 1}


def test_released_table_has_no_identifiers_and_meets_k() -> None:
    """Only generalised quasi-identifiers and numeric features reach the ML engine."""
    clean, _ = engine.preprocess(make_frame())
    released, report = engine.build_released_table(clean, 5)
    for forbidden in ("usn", "name", "email", "phone", "pincode", "gender", "age"):
        assert forbidden not in released.columns
    assert report["after_risk"] == 0 and len(released) > 0


def test_feature_matrix_rows_have_norm_at_most_one() -> None:
    """Objective perturbation needs L2 norm <= 1 for every training row."""
    clean, _ = engine.preprocess(make_frame())
    released, _ = engine.build_released_table(clean, 5)
    assert np.linalg.norm(engine.to_matrix(released), axis=1).max() <= 1 + 1e-9


def test_dp_model_improves_with_epsilon_and_nears_baseline() -> None:
    """Higher epsilon means higher mean accuracy; large epsilon approaches non-private."""
    clean, _ = engine.preprocess(make_frame(600, seed=3))
    sweep = engine.privacy_utility_sweep(clean, ks=(5,), epsilons=(0.1, 25), trials=8, seed=11)
    low, high = sweep["points"]
    assert high["accuracy"] > low["accuracy"] + 0.05
    assert high["accuracy"] >= sweep["baseline"]["accuracy"] - 0.08


def test_dp_logreg_rejects_unbounded_rows_and_bad_epsilon() -> None:
    """Guard the privacy preconditions of the mechanism."""
    with pytest.raises(ValueError):
        fit_dp_logreg(np.full((10, 3), 2.0), np.ones(10), 1.0)
    with pytest.raises(ValueError):
        fit_dp_logreg(np.zeros((10, 3)), np.ones(10), 0.0)


def test_train_release_and_noisy_insights_and_plan() -> None:
    """Train, score held-out rows, release noisy semester insights and a resource plan."""
    clean, _ = engine.preprocess(make_frame())
    model = engine.train_release(clean, 5, 5.0, seed=1)
    assert len(model["weights"]) == len(engine.FEATURE_NAMES)
    assert 0 <= model["holdout_accuracy"] <= 1
    rows = engine.private_semester_insights(clean, model["weights"], 3.0, rng=np.random.default_rng(2))
    assert rows and all(0 <= r["avg_marks"] <= 100 and r["high_risk"] >= 0 for r in rows)
    plan = engine.resource_plan(rows)
    assert all(p["remedial_sections"] * 25 >= p["high_risk"] for p in plan)


def test_too_few_rows_after_k_anonymity_is_rejected() -> None:
    """Refuse to train when privacy suppression leaves too little data."""
    clean, _ = engine.preprocess(make_frame(25))
    with pytest.raises(ValueError):
        engine.train_release(clean, 50, 1.0, seed=1)
