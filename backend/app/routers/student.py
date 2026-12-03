"""Student self-service endpoints with account-linked record access."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import require_roles
from ..models import Attendance, Mark, Placement, Student, User
from ..privacy.differential_privacy import noisy_histogram
from ..services.analytics_service import spend_budget
from ..services.audit_service import record_event

router = APIRouter(prefix="/student", tags=["student"])
student_only = require_roles("student")


def linked_student(db: Session, user: User) -> Student:
    """Resolve only the profile linked to this authenticated student account."""
    profile = db.get(Student, user.student_id) if user.student_id is not None else None
    if profile is None:
        raise HTTPException(status_code=404, detail="Student profile not linked")
    return profile


@router.get("/me")
def student_profile(db: Session = Depends(get_db), user: User = Depends(student_only)) -> dict:
    """Return the authenticated student's own profile."""
    profile = linked_student(db, user)
    record_event(db, user, "student_profile", "self")
    return {field: getattr(profile, field) for field in
            ("id", "usn", "name", "email", "phone", "gender", "age", "department",
             "semester", "pincode", "cgpa")}


@router.get("/my-marks")
def my_marks(db: Session = Depends(get_db), user: User = Depends(student_only)) -> list[dict]:
    """Return marks belonging only to the linked student profile."""
    profile = linked_student(db, user)
    rows = db.query(Mark).filter_by(student_id=profile.id).all()
    record_event(db, user, "student_marks", f"rows={len(rows)}")
    return [{"subject": row.subject, "semester": row.semester,
             "marks": row.marks, "max_marks": row.max_marks} for row in rows]


@router.get("/my-attendance")
def my_attendance(db: Session = Depends(get_db), user: User = Depends(student_only)) -> list[dict]:
    """Return attendance belonging only to the linked student profile."""
    profile = linked_student(db, user)
    rows = db.query(Attendance).filter_by(student_id=profile.id).all()
    record_event(db, user, "student_attendance", f"rows={len(rows)}")
    return [{"subject": row.subject, "percentage": row.percentage} for row in rows]


@router.get("/my-placement")
def my_placement(db: Session = Depends(get_db), user: User = Depends(student_only)) -> dict | None:
    """Return the linked student's placement result, if one exists."""
    profile = linked_student(db, user)
    row = db.query(Placement).filter_by(student_id=profile.id).first()
    record_event(db, user, "student_placement", "self")
    if row is None:
        return None
    return {"company": row.company, "package_lpa": row.package_lpa, "status": row.status}


@router.get("/rank-band")
def rank_band(db: Session = Depends(get_db), user: User = Depends(student_only)) -> dict:
    """Compute a coarse standing band from a private department histogram."""
    profile = linked_student(db, user)
    peers = db.query(Student).filter_by(department=profile.department).all()
    epsilon = spend_budget(db, user, 1.0)
    histogram = noisy_histogram([row.cgpa for row in peers], [0, 5, 6, 7, 8, 9, 10], epsilon)
    percentile = estimate_percentile(histogram, profile.cgpa)
    record_event(db, user, "rank_band", f"epsilon={epsilon}")
    return {"percentile": percentile, "band": percentile_band(percentile),
            "epsilon": epsilon, "noisy": True}


def estimate_percentile(histogram: list[dict], cgpa: float) -> float:
    """Estimate a clamped percentile from noisy histogram bucket counts."""
    below = sum(bucket["count"] for bucket in histogram
                if float(bucket["bin"].split("-")[1]) <= cgpa)
    total = max(sum(bucket["count"] for bucket in histogram), 1.0)
    return max(0.0, min(100.0, below / total * 100))


def percentile_band(percentile: float) -> str:
    """Map the noisy percentile to a broad class standing band."""
    if percentile >= 75:
        return "top 25%"
    if percentile >= 50:
        return "top 25-50%"
    if percentile >= 25:
        return "top 50-75%"
    return "lower 25%"
