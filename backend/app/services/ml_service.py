"""Database access for the ML engine: raw rows in, privacy-layer outputs out."""

import json

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from ..ml import engine
from ..models import Attendance, LmsActivity, Mark, RiskModel, Student, User


def student_frame(db: Session, department: str | None = None) -> pd.DataFrame:
    """One row per student with averaged marks/attendance and LMS engagement (raw, trusted zone)."""
    query = db.query(Student)
    if department:
        query = query.filter(Student.department == department)
    students = query.all()
    if not students:
        return pd.DataFrame()
    ids = [s.id for s in students]
    marks = pd.DataFrame([(m.student_id, m.marks / m.max_marks * 100) for m in
                          db.query(Mark).filter(Mark.student_id.in_(ids)).all()],
                         columns=["student_id", "avg_marks"]).groupby("student_id").mean()
    att = pd.DataFrame([(a.student_id, a.percentage) for a in
                        db.query(Attendance).filter(Attendance.student_id.in_(ids)).all()],
                       columns=["student_id", "avg_attendance"]).groupby("student_id").mean()
    lms = pd.DataFrame([(l.student_id, l.study_hours, l.lms_logins, l.assignment_pct) for l in
                        db.query(LmsActivity).filter(LmsActivity.student_id.in_(ids)).all()],
                       columns=["student_id", "study_hours", "lms_logins", "assignment_pct"]).set_index("student_id")
    base = pd.DataFrame([{"student_id": s.id, "usn": s.usn, "gender": s.gender, "age": s.age,
                          "department": s.department, "semester": s.semester, "pincode": s.pincode}
                         for s in students]).set_index("student_id")
    return base.join(marks).join(att).join(lms).reset_index(drop=True)


def clean_frame(db: Session, department: str | None = None) -> tuple[pd.DataFrame, dict]:
    """Load and preprocess records for the requested scope."""
    return engine.preprocess(student_frame(db, department))


def latest_model(db: Session) -> RiskModel | None:
    """Return the most recently published risk model, if any."""
    return db.query(RiskModel).order_by(RiskModel.id.desc()).first()


def model_summary(row: RiskModel) -> dict:
    """Public description of a published model (no per-student data)."""
    payload = json.loads(row.payload)
    return {"id": row.id, "epsilon": row.epsilon, "k": row.k_value, "created_at": str(row.created_at),
            "rows_used": payload["rows_used"], "holdout_accuracy": payload["holdout_accuracy"],
            "holdout_auc": payload["holdout_auc"], "majority_accuracy": payload["majority_accuracy"],
            "privacy_report": payload["privacy_report"],
            "importance": engine.feature_importance(payload["weights"])}


def publish_model(db: Session, user: User, k: int, epsilon: float, seed: int | None = None) -> RiskModel:
    """Train on institution-wide sanitised data and store the DP model."""
    clean, _ = clean_frame(db)
    if clean.empty:
        raise ValueError("No student records available")
    result = engine.train_release(clean, k, epsilon, seed=seed)
    row = RiskModel(trained_by=user.id, epsilon=epsilon, k_value=k, payload=json.dumps(result))
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def scoped_insights(db: Session, model: RiskModel, department: str | None, epsilon: float) -> dict:
    """Noisy per-semester trend, risk counts and resource plan for one scope."""
    clean, prep = clean_frame(db, department)
    weights = json.loads(model.payload)["weights"]
    rows = engine.private_semester_insights(clean, weights, epsilon) if len(clean) else []
    return {"semesters": rows, "resource_plan": engine.resource_plan(rows),
            "preprocessing": {key: prep[key] for key in ("duplicates_removed", "values_clipped", "missing_filled")}
            if prep else {}, "epsilon": epsilon, "noisy": True}
