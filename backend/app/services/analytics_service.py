"""Department scoping, privacy budgets, and private analytics helpers."""

from datetime import date

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import Attendance, Mark, PrivacyBudgetUsage, PrivacySetting, Student, User
from ..privacy.differential_privacy import noisy_count, noisy_histogram, noisy_mean


def get_privacy_settings(db: Session) -> PrivacySetting:
    """Return the single settings row, initializing safe development defaults."""
    row = db.query(PrivacySetting).first()
    if row is None:
        row = PrivacySetting(k_value=5, default_epsilon=1.0, max_epsilon_staff=2.0, daily_budget=20.0)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def spend_budget(db: Session, user: User, requested: float) -> float:
    """Charge a query to the caller's daily budget and return capped epsilon."""
    settings = get_privacy_settings(db)
    epsilon = min(max(requested, 0.01), settings.max_epsilon_staff)
    charge_budget(db, user, epsilon)
    return epsilon


def charge_budget(db: Session, user: User, epsilon_cost: float) -> None:
    """Charge a composed query cost without applying the per-query epsilon cap."""
    if epsilon_cost <= 0:
        raise HTTPException(status_code=422, detail="Privacy cost must be positive")
    settings = get_privacy_settings(db)
    today = date.today()
    usage = db.query(PrivacyBudgetUsage).filter_by(user_id=user.id, usage_date=today).first()
    if usage is None:
        usage = PrivacyBudgetUsage(user_id=user.id, usage_date=today, epsilon_used=0.0)
        db.add(usage)
        db.flush()
    if usage.epsilon_used + epsilon_cost > settings.daily_budget:
        raise HTTPException(status_code=429, detail="Daily privacy budget exhausted")
    usage.epsilon_used += epsilon_cost
    db.commit()


def department_students(db: Session, user: User) -> list[Student]:
    """Return all students only for admins or the caller's assigned department."""
    query = db.query(Student)
    if user.role == "staff":
        query = query.filter(Student.department == user.department)
    return query.all()


def private_overview(db: Session, user: User, epsilon: float) -> dict:
    """Build a differentially private overview from scoped department records."""
    students = department_students(db, user)
    student_ids = [student.id for student in students]
    marks = db.query(Mark).filter(Mark.student_id.in_(student_ids)).all() if student_ids else []
    attendance = db.query(Attendance).filter(Attendance.student_id.in_(student_ids)).all() if student_ids else []
    scores = [mark.marks for mark in marks]
    passes = [float(mark.marks / mark.max_marks >= 0.5) for mark in marks]
    attendance_values = [row.percentage for row in attendance]
    component_epsilon = epsilon / 5
    return {
        "students": noisy_count(len(students), component_epsilon),
        "average_marks": noisy_mean(scores, component_epsilon),
        "pass_pct": 100 * noisy_mean(passes, component_epsilon, bounds=(0, 1)),
        "attendance": noisy_mean(attendance_values, component_epsilon),
        "attendance_histogram": noisy_histogram(
            attendance_values, [0, 60, 75, 90, 100], component_epsilon
        ),
    }


def private_subject_means(db: Session, user: User, epsilon: float) -> list[dict]:
    """Return one private mean per subject in the authorized department."""
    students = department_students(db, user)
    ids = [student.id for student in students]
    marks = db.query(Mark).filter(Mark.student_id.in_(ids)).all() if ids else []
    subjects = sorted({mark.subject for mark in marks})
    component_epsilon = epsilon / max(len(subjects), 1)
    return [{"subject": subject, "average": noisy_mean(
        [mark.marks for mark in marks if mark.subject == subject], component_epsilon
    )} for subject in subjects]
