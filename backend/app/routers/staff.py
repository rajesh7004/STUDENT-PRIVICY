"""Department-scoped staff analytics endpoints."""

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..constants import PASS_MARK_PERCENT
from ..dependencies import require_roles
from ..models import Attendance, Mark, Student, User
from ..privacy.differential_privacy import noisy_count, noisy_histogram
from ..privacy.k_anonymity import anonymize
from ..privacy.utility import private_utility_curve
from ..schemas import (AttendanceCreate, AttendanceUpdate, MarkCreate, MarkUpdate,
                       StaffStudentUpdate, StaffSubjectCreate, StaffSubjectUpdate)
from ..services.analytics_service import (charge_budget, department_students, get_privacy_settings,
                                           private_overview, private_subject_means, spend_budget)
from ..services import ml_service
from ..services.audit_service import record_event

router = APIRouter(prefix="/staff", tags=["staff"])
staff_only = require_roles("staff")


def managed_student(db: Session, user: User, student_id: int) -> Student:
    """Return a student only when they belong to the staff member's department."""
    student = db.get(Student, student_id)
    if student is None or student.department != user.department:
        raise HTTPException(status_code=404, detail="Student is not available in your department")
    return student


def student_summary(student: Student) -> dict:
    """Serialize the basic profile details editable by department staff."""
    fields = ("id", "usn", "name", "email", "phone", "gender", "age", "department", "semester", "pincode", "cgpa")
    return {field: getattr(student, field) for field in fields}


def mark_summary(mark: Mark) -> dict:
    """Serialize one mark record for the staff management interface."""
    return {"id": mark.id, "subject": mark.subject, "semester": mark.semester,
            "marks": mark.marks, "max_marks": mark.max_marks}


def attendance_summary(row: Attendance) -> dict:
    """Serialize one subject attendance record for staff editing."""
    return {"id": row.id, "subject": row.subject, "percentage": row.percentage}


def subject_summary(db: Session, student: Student) -> list[dict]:
    """Combine the latest mark and attendance rows for each student subject."""
    marks = db.query(Mark).filter_by(student_id=student.id).order_by(Mark.id.desc()).all()
    attendance_rows = db.query(Attendance).filter_by(student_id=student.id).order_by(Attendance.id.desc()).all()
    subjects: dict[str, dict] = {}
    for mark in marks:
        subjects.setdefault(mark.subject, {"subject": mark.subject, "marks": mark.marks,
            "max_marks": mark.max_marks, "attendance": None})
    for row in attendance_rows:
        subjects.setdefault(row.subject, {"subject": row.subject, "marks": None,
            "max_marks": None, "attendance": row.percentage})
        if subjects[row.subject]["attendance"] is None:
            subjects[row.subject]["attendance"] = row.percentage
    return [subjects[name] for name in sorted(subjects, key=str.casefold)]


def write_subject_audit(db: Session, user: User, student: Student, subject: str, action: str) -> None:
    """Record only the student USN, subject and operation for a subject change."""
    record_event(db, user, action, f"usn={student.usn}; subject={subject}; action={action}")


@router.get("/summary")
def department_summary(db: Session = Depends(get_db), user: User = Depends(staff_only)) -> dict:
    """Return exact department student and pass counts for staff only."""
    students = db.query(Student.id).filter(Student.department == user.department).all()
    student_ids = [row.id for row in students]
    marks_by_student: dict[int, list[Mark]] = {}
    if student_ids:
        marks = db.query(Mark).filter(Mark.student_id.in_(student_ids)).all()
        for mark in marks:
            marks_by_student.setdefault(mark.student_id, []).append(mark)
    passed = sum(1 for rows in marks_by_student.values()
                 if all(row.max_marks > 0 and row.marks >= row.max_marks * PASS_MARK_PERCENT / 100 for row in rows))
    failed = len(marks_by_student) - passed
    marked_students = len(marks_by_student)
    return {"department": user.department, "total_students": len(student_ids),
            "passed": passed, "failed": failed, "no_marks_yet": len(student_ids) - marked_students,
            "passing_percentage": round(100 * passed / marked_students, 1) if marked_students else None}


@router.get("/privacy-limits")
def privacy_limits(db: Session = Depends(get_db), user: User = Depends(staff_only)) -> dict:
    """Expose only the administrator's epsilon controls to the staff UI."""
    privacy = get_privacy_settings(db)
    return {"max_epsilon": privacy.max_epsilon_staff, "daily_budget": privacy.daily_budget}


@router.get("/students/manage")
def managed_students(db: Session = Depends(get_db), user: User = Depends(staff_only)) -> list[dict]:
    """List basic details for students assigned to the caller's department."""
    rows = department_students(db, user)
    record_event(db, user, "view_managed_students", f"rows={len(rows)}")
    return [student_summary(row) for row in rows]


@router.put("/students/{student_id}")
def update_managed_student(student_id: int, body: StaffStudentUpdate,
                           db: Session = Depends(get_db), user: User = Depends(staff_only)) -> dict:
    """Update basic data for a student within the caller's department."""
    student = managed_student(db, user, student_id)
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(student, field, value)
    try:
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="USN is already in use") from error
    record_event(db, user, "update_student_details", f"student_id={student_id}")
    return student_summary(student)


@router.get("/students/{student_id}/marks")
def student_marks(student_id: int, db: Session = Depends(get_db),
                  user: User = Depends(staff_only)) -> list[dict]:
    """List marks for an authorized department student."""
    student = managed_student(db, user, student_id)
    rows = db.query(Mark).filter_by(student_id=student.id).order_by(Mark.id).all()
    return [mark_summary(row) for row in rows]


@router.get("/students/{student_id}/subjects")
def student_subjects(student_id: int, db: Session = Depends(get_db),
                     user: User = Depends(staff_only)) -> list[dict]:
    """List a department student's subjects, marks and attendance together."""
    student = managed_student(db, user, student_id)
    return subject_summary(db, student)


@router.put("/students/{student_id}/subjects/{subject}")
def update_student_subject(student_id: int, subject: str, body: StaffSubjectUpdate,
                           db: Session = Depends(get_db), user: User = Depends(staff_only)) -> dict:
    """Update an existing subject's marks and/or attendance for this department."""
    student = managed_student(db, user, student_id)
    marks = db.query(Mark).filter_by(student_id=student.id, subject=subject).order_by(Mark.id.desc()).all()
    attendance_rows = db.query(Attendance).filter_by(student_id=student.id, subject=subject).order_by(Attendance.id.desc()).all()
    mark = marks[0] if marks else None
    attendance = attendance_rows[0] if attendance_rows else None
    if mark is None and attendance is None:
        raise HTTPException(status_code=404, detail="Subject is not recorded for this student")
    changes = {key: value for key, value in body.model_dump(exclude_unset=True).items() if value is not None}
    if "marks" in changes or "max_marks" in changes:
        proposed_marks = changes.get("marks", mark.marks if mark else 0)
        proposed_max = changes.get("max_marks", mark.max_marks if mark else 100)
        if proposed_marks > proposed_max:
            raise HTTPException(status_code=422, detail="Marks cannot exceed maximum marks")
        if mark is None:
            mark = Mark(student_id=student.id, subject=subject, semester=student.semester,
                        marks=proposed_marks, max_marks=proposed_max)
            db.add(mark)
        else:
            mark.marks = proposed_marks
            mark.max_marks = proposed_max
    if "attendance" in changes:
        if attendance is None:
            attendance = Attendance(student_id=student.id, subject=subject, percentage=changes["attendance"])
            db.add(attendance)
        else:
            attendance.percentage = changes["attendance"]
    try:
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Subject records could not be updated") from error
    write_subject_audit(db, user, student, subject, "update_student_subject")
    return next(row for row in subject_summary(db, student) if row["subject"] == subject)


@router.post("/students/{student_id}/subjects", status_code=201)
def add_student_subject(student_id: int, body: StaffSubjectCreate,
                        db: Session = Depends(get_db), user: User = Depends(staff_only)) -> dict:
    """Add a new subject, rejecting an existing mark or attendance subject."""
    student = managed_student(db, user, student_id)
    subject = body.subject.strip()
    if len(subject) < 2:
        raise HTTPException(status_code=422, detail="Subject name must contain at least two characters")
    if body.marks > body.max_marks:
        raise HTTPException(status_code=422, detail="Marks cannot exceed maximum marks")
    duplicate_mark = db.query(Mark.id).filter(Mark.student_id == student.id,
                                               func.lower(Mark.subject) == subject.casefold()).first()
    duplicate_attendance = db.query(Attendance.id).filter(Attendance.student_id == student.id,
                                                           func.lower(Attendance.subject) == subject.casefold()).first()
    if duplicate_mark or duplicate_attendance:
        raise HTTPException(status_code=409, detail="Subject already exists for this student")
    mark = Mark(student_id=student.id, subject=subject, semester=student.semester,
                marks=body.marks, max_marks=body.max_marks)
    attendance = Attendance(student_id=student.id, subject=subject, percentage=body.attendance)
    db.add_all([mark, attendance])
    try:
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Subject records could not be created") from error
    write_subject_audit(db, user, student, subject, "add_student_subject")
    return {"subject": subject, "marks": mark.marks, "max_marks": mark.max_marks,
            "attendance": attendance.percentage}


@router.delete("/students/{student_id}/subjects/{subject}", status_code=204)
def delete_student_subject(student_id: int, subject: str, db: Session = Depends(get_db),
                           user: User = Depends(staff_only)) -> None:
    """Remove a subject's mark and attendance rows within the staff department."""
    student = managed_student(db, user, student_id)
    mark_count = db.query(Mark).filter_by(student_id=student.id, subject=subject).delete(synchronize_session=False)
    attendance_count = db.query(Attendance).filter_by(student_id=student.id, subject=subject).delete(synchronize_session=False)
    if not mark_count and not attendance_count:
        db.rollback()
        raise HTTPException(status_code=404, detail="Subject is not recorded for this student")
    try:
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Subject records could not be deleted") from error
    write_subject_audit(db, user, student, subject, "delete_student_subject")


@router.post("/students/{student_id}/marks", status_code=201)
def add_mark(student_id: int, body: MarkCreate, db: Session = Depends(get_db),
             user: User = Depends(staff_only)) -> dict:
    """Add a subject mark to an authorized department student's record."""
    student = managed_student(db, user, student_id)
    if body.marks > body.max_marks:
        raise HTTPException(status_code=422, detail="Marks cannot exceed maximum marks")
    row = Mark(student_id=student.id, **body.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    record_event(db, user, "add_student_mark", f"student_id={student_id}; mark_id={row.id}")
    return mark_summary(row)


@router.put("/marks/{mark_id}")
def update_mark(mark_id: int, body: MarkUpdate, db: Session = Depends(get_db),
                user: User = Depends(staff_only)) -> dict:
    """Update a mark after checking the record belongs to the staff department."""
    row = db.get(Mark, mark_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Mark record not found")
    managed_student(db, user, row.student_id)
    changes = body.model_dump(exclude_unset=True)
    proposed_marks = changes.get("marks", row.marks)
    proposed_max = changes.get("max_marks", row.max_marks)
    if proposed_marks > proposed_max:
        raise HTTPException(status_code=422, detail="Marks cannot exceed maximum marks")
    for field, value in changes.items():
        setattr(row, field, value)
    db.commit()
    record_event(db, user, "update_student_mark", f"mark_id={mark_id}")
    return mark_summary(row)


@router.get("/students/{student_id}/attendance")
def student_attendance(student_id: int, db: Session = Depends(get_db),
                       user: User = Depends(staff_only)) -> list[dict]:
    """List attendance percentages for an authorized department student."""
    student = managed_student(db, user, student_id)
    rows = db.query(Attendance).filter_by(student_id=student.id).order_by(Attendance.id).all()
    return [attendance_summary(row) for row in rows]


@router.post("/students/{student_id}/attendance", status_code=201)
def add_attendance(student_id: int, body: AttendanceCreate, db: Session = Depends(get_db),
                   user: User = Depends(staff_only)) -> dict:
    """Add a subject attendance percentage for an authorized department student."""
    student = managed_student(db, user, student_id)
    row = Attendance(student_id=student.id, **body.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    record_event(db, user, "add_student_attendance", f"student_id={student_id}; attendance_id={row.id}")
    return attendance_summary(row)


@router.put("/attendance/{attendance_id}")
def update_attendance(attendance_id: int, body: AttendanceUpdate,
                      db: Session = Depends(get_db), user: User = Depends(staff_only)) -> dict:
    """Update an attendance percentage after department authorization."""
    row = db.get(Attendance, attendance_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Attendance record not found")
    managed_student(db, user, row.student_id)
    row.percentage = body.percentage
    db.commit()
    record_event(db, user, "update_student_attendance", f"attendance_id={attendance_id}")
    return attendance_summary(row)


@router.get("/analytics/{metric}")
def analytics(metric: str, epsilon: float = Query(default=1.0, gt=0, le=10),
              db: Session = Depends(get_db), user: User = Depends(staff_only)) -> dict:
    """Run a capped, department-only private aggregate and audit the query."""
    settings = get_privacy_settings(db)
    if epsilon > settings.max_epsilon_staff:
        raise HTTPException(status_code=422, detail="Epsilon exceeds the administrator limit")
    spent_epsilon = spend_budget(db, user, epsilon)
    if metric == "overview":
        result = private_overview(db, user, spent_epsilon)
    elif metric == "marks-by-subject":
        result = {"items": private_subject_means(db, user, spent_epsilon)}
    elif metric == "pass-rate":
        overview_data = private_overview(db, user, spent_epsilon)
        result = {"pass_pct": overview_data["pass_pct"]}
    elif metric == "attendance":
        result = {"histogram": private_overview(db, user, spent_epsilon)["attendance_histogram"]}
    elif metric == "at-risk":
        students = department_students(db, user)
        ids = [row.id for row in students]
        marks = db.query(Mark).filter(Mark.student_id.in_(ids)).all() if ids else []
        result = {"count": noisy_count(sum(mark.marks / mark.max_marks < 0.5 for mark in marks), spent_epsilon)}
    else:
        raise HTTPException(status_code=404, detail="Unknown analytics metric")
    record_event(db, user, "analytics", f"{metric}; epsilon={spent_epsilon}")
    return {**result, "epsilon": spent_epsilon, "noisy": True}


@router.get("/anonymized-students")
def anonymized_students(db: Session = Depends(get_db), user: User = Depends(staff_only)) -> dict:
    """Return generalized rows after enforcing the configured k threshold."""
    rows = department_students(db, user)
    frame = pd.DataFrame([{
        "usn": row.usn, "name": row.name, "email": row.email, "phone": row.phone,
        "gender": row.gender, "age": row.age, "department": row.department,
        "semester": row.semester, "pincode": row.pincode, "cgpa": row.cgpa,
    } for row in rows])
    protected, report = anonymize(frame, get_privacy_settings(db).k_value)
    record_event(db, user, "anonymized_students", str(report))
    return {"rows": protected.to_dict(orient="records"), "report": report}


@router.get("/comparison")
def comparison(db: Session = Depends(get_db), user: User = Depends(staff_only)) -> list[dict]:
    """Return only noisy department estimates and charge their composed cost."""
    students = department_students(db, user)
    ids = [row.id for row in students]
    marks = db.query(Mark).filter(Mark.student_id.in_(ids)).all() if ids else []
    privacy = get_privacy_settings(db)
    curve, cost = private_utility_curve(
        [mark.marks for mark in marks], privacy.max_epsilon_staff, 0.1
    )
    charge_budget(db, user, cost)
    record_event(db, user, "comparison", f"department={user.department}; epsilon_cost={cost}")
    return curve


@router.get("/ml/insights")
def ml_insights(epsilon: float = Query(default=1.0, gt=0, le=10),
                db: Session = Depends(get_db), user: User = Depends(staff_only)) -> dict:
    """Department-only noisy dropout-risk trends and resource plan; charges the privacy budget."""
    settings = get_privacy_settings(db)
    if epsilon > settings.max_epsilon_staff:
        raise HTTPException(status_code=422, detail="Epsilon exceeds the administrator limit")
    model = ml_service.latest_model(db)
    if model is None:
        raise HTTPException(status_code=409, detail="The administrator has not published a risk model yet")
    spent = spend_budget(db, user, epsilon)
    result = ml_service.scoped_insights(db, model, user.department, spent)
    summary = ml_service.model_summary(model)
    record_event(db, user, "ml_insights", f"department={user.department}; epsilon={spent}")
    return {**result, "model": {key: summary[key] for key in
            ("epsilon", "k", "holdout_accuracy", "importance")}}
