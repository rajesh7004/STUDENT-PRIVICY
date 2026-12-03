"""Administrator account, data import, and privacy control endpoints."""

import io

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import require_roles
from ..models import (Attendance, AuditLog, LmsActivity, Mark, Placement, PrivacyBudgetUsage,
                      PrivacySetting, RiskModel, Student, User)
from ..schemas import MlTrainRequest, PasswordResetRequest, PrivacySettingsUpdate, StudentCreate, UserCreate, UserUpdate
from ..security import hash_password
from ..services.analytics_service import get_privacy_settings
from ..services.audit_service import record_event
from ..privacy.utility import utility_curve
from ..ml import engine as ml_engine
from ..services import ml_service

router = APIRouter(prefix="/admin", tags=["admin"])
admin_only = require_roles("admin")
DATASETS = {
    "students": (Student, {"usn", "name", "email", "phone", "gender", "age", "department", "semester", "pincode", "cgpa"}),
    "marks": (Mark, {"student_id", "subject", "semester", "marks", "max_marks"}),
    "attendance": (Attendance, {"student_id", "subject", "percentage"}),
    "placements": (Placement, {"student_id", "company", "package_lpa", "status"}),
}


def serialize_user(user: User) -> dict:
    """Expose account management fields while never returning password hashes."""
    return {"id": user.id, "username": user.username, "email": user.email,
            "role": user.role, "department": user.department, "student_id": user.student_id,
            "is_active": user.is_active}


def serialize_student(student: Student) -> dict:
    """Serialize a complete profile for administrator-only raw data views."""
    fields = ("id", "usn", "name", "email", "phone", "gender", "age",
              "department", "semester", "pincode", "cgpa")
    return {field: getattr(student, field) for field in fields}


@router.get("/overview")
def overview(db: Session = Depends(get_db), user: User = Depends(admin_only)) -> dict:
    """Return high-level institution-wide administrative indicators."""
    students = db.query(Student).all()
    staff_count = db.query(User).filter_by(role="staff", is_active=True).count()
    departments = {student.department for student in students}
    result = {"total_students": len(students), "staff": staff_count,
              "departments": len(departments),
              "average_cgpa": sum(s.cgpa for s in students) / max(len(students), 1)}
    record_event(db, user, "admin_overview", "institution aggregates")
    return result


@router.get("/analytics")
def institution_analytics(db: Session = Depends(get_db), user: User = Depends(admin_only)) -> list[dict]:
    """Summarize pass, attendance, and placement outcomes by department."""
    students = db.query(Student).all()
    report = []
    for department in sorted({row.department for row in students}):
        dept_students = [row for row in students if row.department == department]
        ids = [row.id for row in dept_students]
        marks = db.query(Mark).filter(Mark.student_id.in_(ids)).all()
        attendance = db.query(Attendance).filter(Attendance.student_id.in_(ids)).all()
        placements = db.query(Placement).filter(Placement.student_id.in_(ids)).all()
        report.append({
            "department": department,
            "pass_pct": 100 * sum(mark.marks / mark.max_marks >= 0.5 for mark in marks) / max(len(marks), 1),
            "attendance": sum(row.percentage for row in attendance) / max(len(attendance), 1),
            "placed": len({row.student_id for row in placements if row.status.lower() == "placed"}),
            "placement_pct": 100 * len({row.student_id for row in placements if row.status.lower() == "placed"}) / max(len(dept_students), 1),
        })
    record_event(db, user, "institution_analytics", f"departments={len(report)}")
    return report


@router.get("/users")
def list_users(response: Response, role: str | None = Query(default=None, pattern="^(staff|student|admin)$"),
               department: str | None = None, is_active: bool | None = None,
               q: str | None = Query(default=None, max_length=100), skip: int = Query(default=0, ge=0),
               limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db),
               user: User = Depends(admin_only)) -> list[dict]:
    """Return a searchable, paginated account directory for administrators."""
    query = db.query(User)
    if role:
        query = query.filter(User.role == role)
    if department:
        query = query.filter(User.department == department)
    if is_active is not None:
        query = query.filter(User.is_active.is_(is_active))
    if q:
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        query = query.filter(or_(User.username.ilike(pattern, escape="\\"),
                                 User.email.ilike(pattern, escape="\\")))
    response.headers["X-Total-Count"] = str(query.with_entities(func.count(User.id)).scalar() or 0)
    rows = query.outerjoin(Student, User.student_id == Student.id).add_columns(Student.usn, Student.name)
    rows = rows.order_by(User.id).offset(skip).limit(limit).all()
    return [{**serialize_user(account), "usn": usn, "student_name": name} for account, usn, name in rows]


def escaped_search_pattern(value: str) -> str:
    """Escape SQL LIKE wildcards in user supplied search text."""
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


@router.get("/staff-logins")
def staff_logins(response: Response, q: str | None = Query(default=None, max_length=100),
                 department: str | None = None, is_active: bool | None = None,
                 skip: int = Query(default=0, ge=0), limit: int = Query(default=50, ge=1, le=200),
                 db: Session = Depends(get_db), user: User = Depends(admin_only)) -> list[dict]:
    """Return a filtered, paginated list of staff login accounts."""
    query = db.query(User).filter(User.role == "staff")
    if department:
        query = query.filter(User.department == department)
    if is_active is not None:
        query = query.filter(User.is_active.is_(is_active))
    if q:
        query = query.filter(User.username.ilike(escaped_search_pattern(q), escape="\\"))
    response.headers["X-Total-Count"] = str(query.with_entities(func.count(User.id)).scalar() or 0)
    rows = query.order_by(User.id).offset(skip).limit(limit).all()
    return [{"id": row.id, "username": row.username, "role": row.role,
             "department": row.department, "is_active": row.is_active, "email": row.email} for row in rows]


@router.get("/student-logins")
def student_logins(response: Response, q: str | None = Query(default=None, max_length=100),
                   department: str | None = None, is_active: bool | None = None,
                   skip: int = Query(default=0, ge=0), limit: int = Query(default=50, ge=1, le=200),
                   db: Session = Depends(get_db), user: User = Depends(admin_only)) -> list[dict]:
    """Return student login accounts and their linked student name and USN."""
    query = db.query(User, Student).outerjoin(Student, User.student_id == Student.id)
    query = query.filter(User.role == "student")
    if department:
        query = query.filter(func.coalesce(Student.department, User.department) == department)
    if is_active is not None:
        query = query.filter(User.is_active.is_(is_active))
    if q:
        pattern = escaped_search_pattern(q)
        query = query.filter(or_(User.username.ilike(pattern, escape="\\"),
                                 Student.name.ilike(pattern, escape="\\"),
                                 Student.usn.ilike(pattern, escape="\\")))
    response.headers["X-Total-Count"] = str(query.with_entities(func.count(User.id)).scalar() or 0)
    rows = query.order_by(User.id).offset(skip).limit(limit).all()
    return [{"id": account.id, "username": account.username, "role": account.role,
             "department": student.department if student else account.department,
             "is_active": account.is_active, "name": student.name if student else None,
             "usn": student.usn if student else None, "student_id": account.student_id,
             "email": account.email} for account, student in rows]


@router.post("/users", status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db), user: User = Depends(admin_only)) -> dict:
    """Create a staff or student login with a bcrypt password hash."""
    if body.role not in {"admin", "staff", "student"}:
        raise HTTPException(status_code=422, detail="Role must be admin, staff, or student")
    if body.role == "student" and (body.student_id is None or db.get(Student, body.student_id) is None):
        raise HTTPException(status_code=422, detail="Student accounts must link to an existing profile")
    if db.query(User).filter_by(username=body.username).first():
        raise HTTPException(status_code=409, detail="Username already exists")
    if db.query(User).filter_by(email=body.email).first():
        raise HTTPException(status_code=409, detail="Email already exists")
    account = User(username=body.username, email=body.email, password_hash=hash_password(body.password),
                   role=body.role, department=body.department, student_id=body.student_id)
    db.add(account)
    try:
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Username or email already exists") from error
    db.refresh(account)
    record_event(db, user, "create_user", account.username)
    return serialize_user(account)


@router.post("/students", status_code=201)
def create_student(body: StudentCreate, db: Session = Depends(get_db),
                   user: User = Depends(admin_only)) -> dict:
    """Create one student profile and its linked student portal account together."""
    if db.query(Student).filter_by(usn=body.usn).first():
        raise HTTPException(status_code=409, detail="USN already exists")
    if db.query(User).filter_by(username=body.username).first():
        raise HTTPException(status_code=409, detail="Username already exists")
    if db.query(User).filter_by(email=body.email).first():
        raise HTTPException(status_code=409, detail="Email already exists")
    profile = Student(
        usn=body.usn, name=body.name, email=body.email, phone=body.phone,
        gender=body.gender, age=body.age, department=body.department,
        semester=body.semester, pincode=body.pincode, cgpa=body.cgpa,
    )
    db.add(profile)
    try:
        db.flush()
        account = User(
            username=body.username, email=body.email, password_hash=hash_password(body.password),
            role="student", department=body.department, student_id=profile.id,
        )
        db.add(account)
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="USN, username, or email already exists") from error
    db.refresh(profile)
    db.refresh(account)
    record_event(db, user, "create_student", f"student_id={profile.id}; username={account.username}")
    return {"student": serialize_student(profile), "account": serialize_user(account)}


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserUpdate, db: Session = Depends(get_db),
                user: User = Depends(admin_only)) -> dict:
    """Edit an account or deactivate it without deleting audit references."""
    account = db.get(User, user_id)
    if account is None:
        raise HTTPException(status_code=404, detail="User not found")
    changes = body.model_dump(exclude_unset=True)
    password = changes.pop("password", None)
    if "role" in changes and changes["role"] not in {"admin", "staff", "student"}:
        raise HTTPException(status_code=422, detail="Unknown role")
    student_id = changes.get("student_id", account.student_id)
    target_role = changes.get("role", account.role)
    if target_role == "student" and not student_id:
        raise HTTPException(status_code=422, detail="Student accounts must link to a student profile")
    if student_id is not None and db.get(Student, student_id) is None:
        raise HTTPException(status_code=422, detail="Student profile not found")
    for field, value in changes.items():
        setattr(account, field, value)
    if password:
        account.password_hash = hash_password(password)
    try:
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Account update conflicts with existing data") from error
    record_event(db, user, "update_user", str(user_id))
    return serialize_user(account)


@router.post("/users/{user_id}/reset-password")
def reset_user_password(user_id: int, body: PasswordResetRequest | None = None,
                        db: Session = Depends(get_db),
                        user: User = Depends(admin_only)) -> dict:
    """Set a staff or student password supplied by the administrator."""
    account = db.get(User, user_id)
    if account is None:
        raise HTTPException(status_code=404, detail="User not found")
    if account.role not in {"staff", "student"}:
        raise HTTPException(status_code=403, detail="Only staff and student passwords can be reset")
    if body is None:
        raise HTTPException(status_code=422, detail="New password and confirmation are required")
    password = body.new_password
    usn = db.get(Student, account.student_id).usn if account.role == "student" and account.student_id else ""
    if password != body.confirm_password:
        raise HTTPException(status_code=422, detail="Passwords do not match")
    if len(password) < 8 or not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters and include a letter and a digit")
    if password.casefold() in {account.username.casefold(), usn.casefold()}:
        raise HTTPException(status_code=422, detail="Password cannot equal the username or USN")
    account.password_hash = hash_password(password)
    db.add(AuditLog(user_id=user.id, action="password_reset",
                    details=f"role={account.role}; username={account.username}"))
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(status_code=409, detail="Password reset could not be completed") from None
    return {"username": account.username}


@router.delete("/users/{user_id}", status_code=204)
def deactivate_user(user_id: int, db: Session = Depends(get_db),
                    user: User = Depends(admin_only)) -> None:
    """Disable an account while retaining its historical audit trail."""
    account = db.get(User, user_id)
    if account is None:
        raise HTTPException(status_code=404, detail="User not found")
    account.is_active = False
    db.commit()
    record_event(db, user, "deactivate_user", str(user_id))


def ensure_admin_can_be_deleted(target: User, actor: User, db: Session) -> None:
    """Protect the current administrator and the final active administrator."""
    if target.id == actor.id:
        raise HTTPException(status_code=409, detail="You cannot delete your own account")
    if target.role == "admin" and target.is_active:
        active_admins = db.query(User).filter_by(role="admin", is_active=True).count()
        if active_admins <= 1:
            raise HTTPException(status_code=409, detail="The last active admin account cannot be deleted")


def preserve_user_history(db: Session, user_ids: list[int]) -> None:
    """Keep audit and model history while removing account-owned budget rows."""
    if not user_ids:
        return
    db.query(AuditLog).filter(AuditLog.user_id.in_(user_ids)).update(
        {AuditLog.user_id: None}, synchronize_session=False)
    db.query(RiskModel).filter(RiskModel.trained_by.in_(user_ids)).update(
        {RiskModel.trained_by: None}, synchronize_session=False)
    db.query(PrivacySetting).filter(PrivacySetting.updated_by.in_(user_ids)).update(
        {PrivacySetting.updated_by: None}, synchronize_session=False)
    db.query(PrivacyBudgetUsage).filter(PrivacyBudgetUsage.user_id.in_(user_ids)).delete(
        synchronize_session=False)


@router.delete("/users/{user_id}/permanent", status_code=204)
def permanently_delete_user(user_id: int, db: Session = Depends(get_db),
                            user: User = Depends(admin_only)) -> None:
    """Permanently remove a staff or admin account while preserving its history."""
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    ensure_admin_can_be_deleted(target, user, db)
    if target.role == "student":
        raise HTTPException(status_code=409, detail="Delete student accounts through the student records endpoint")
    details = f"role={target.role}; username={target.username}; department={target.department or ''}"
    try:
        preserve_user_history(db, [target.id])
        db.delete(target)
        db.add(AuditLog(user_id=user.id, action="delete_user", details=details[:500]))
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Account could not be deleted safely") from error


@router.delete("/students/{student_id}", status_code=204)
def permanently_delete_student(student_id: int, db: Session = Depends(get_db),
                               user: User = Depends(admin_only)) -> None:
    """Atomically remove a student profile, linked login, and academic records."""
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")
    accounts = db.query(User).filter(User.student_id == student.id).all()
    if any(account.role != "student" for account in accounts):
        raise HTTPException(status_code=409, detail="Only student accounts can be deleted through student records")
    student_user_ids = [account.id for account in accounts]
    details = f"role=student; usn={student.usn}; department={student.department}"
    try:
        db.query(Mark).filter(Mark.student_id == student.id).delete(synchronize_session=False)
        db.query(Attendance).filter(Attendance.student_id == student.id).delete(synchronize_session=False)
        db.query(Placement).filter(Placement.student_id == student.id).delete(synchronize_session=False)
        db.query(LmsActivity).filter(LmsActivity.student_id == student.id).delete(synchronize_session=False)
        preserve_user_history(db, student_user_ids)
        for account in accounts:
            db.delete(account)
        db.delete(student)
        db.add(AuditLog(user_id=user.id, action="delete_student", details=details[:500]))
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Student records could not be deleted safely") from error


@router.get("/privacy-settings")
def read_privacy_settings(db: Session = Depends(get_db), user: User = Depends(admin_only)) -> dict:
    """Read the active k-anonymity and differential privacy limits."""
    settings = get_privacy_settings(db)
    return {field: getattr(settings, field) for field in
            ("k_value", "default_epsilon", "max_epsilon_staff", "daily_budget")}


@router.put("/privacy-settings")
def update_privacy_settings(body: PrivacySettingsUpdate, db: Session = Depends(get_db),
                            user: User = Depends(admin_only)) -> dict:
    """Persist validated privacy controls and record the administrator change."""
    settings = get_privacy_settings(db)
    for field, value in body.model_dump().items():
        setattr(settings, field, value)
    settings.updated_by = user.id
    db.commit()
    record_event(db, user, "privacy_settings", str(body.model_dump()))
    return {"ok": True}


@router.get("/audit-logs")
def audit_logs(db: Session = Depends(get_db), user: User = Depends(admin_only)) -> list[dict]:
    """Return recent audit events in newest-first order."""
    rows = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(500).all()
    return [{"id": row.id, "user_id": row.user_id, "action": row.action,
             "details": row.details, "timestamp": str(row.timestamp)} for row in rows]


@router.get("/raw/students")
def raw_students(db: Session = Depends(get_db), user: User = Depends(admin_only)) -> list[dict]:
    """Expose raw profiles only to administrators and audit that access."""
    rows = db.query(Student).all()
    record_event(db, user, "view_raw_students", f"rows={len(rows)}")
    return [serialize_student(row) for row in rows]


@router.get("/students")
def list_students(response: Response, q: str | None = Query(default=None, max_length=100),
                  department: str | None = None, semester: int | None = Query(default=None, ge=1, le=12),
                  gender: str | None = None, min_cgpa: float | None = Query(default=None, ge=0, le=10),
                  max_cgpa: float | None = Query(default=None, ge=0, le=10),
                  skip: int = Query(default=0, ge=0), limit: int = Query(default=50, ge=1, le=200),
                  db: Session = Depends(get_db), user: User = Depends(admin_only)) -> list[dict]:
    """Return searchable, paginated full student details to administrators only."""
    if min_cgpa is not None and max_cgpa is not None and min_cgpa > max_cgpa:
        raise HTTPException(status_code=422, detail="Minimum CGPA cannot exceed maximum CGPA")
    query = db.query(Student)
    if department:
        query = query.filter(Student.department == department)
    if semester is not None:
        query = query.filter(Student.semester == semester)
    if gender:
        query = query.filter(Student.gender == gender)
    if min_cgpa is not None:
        query = query.filter(Student.cgpa >= min_cgpa)
    if max_cgpa is not None:
        query = query.filter(Student.cgpa <= max_cgpa)
    if q:
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        query = query.filter(or_(Student.name.ilike(pattern, escape="\\"),
                                 Student.usn.ilike(pattern, escape="\\"),
                                 Student.email.ilike(pattern, escape="\\")))
    response.headers["X-Total-Count"] = str(query.with_entities(func.count(Student.id)).scalar() or 0)
    rows = query.order_by(Student.id).offset(skip).limit(limit).all()
    return [serialize_student(row) for row in rows]


@router.post("/upload/{dataset}")
async def upload_dataset(dataset: str, file: UploadFile = File(...),
                         db: Session = Depends(get_db), user: User = Depends(admin_only)) -> dict:
    """Validate and atomically import one supported CSV dataset."""
    if dataset not in DATASETS:
        raise HTTPException(status_code=404, detail="Unknown dataset")
    model, allowed_fields = DATASETS[dataset]
    try:
        frame = pd.read_csv(io.BytesIO(await file.read()))
        if frame.empty or not set(frame.columns).intersection(allowed_fields):
            raise ValueError("CSV is empty or has no recognized columns")
        rows = [{key: value for key, value in row.items()
                 if key in allowed_fields and pd.notna(value)} for row in frame.to_dict("records")]
        db.add_all([model(**row) for row in rows])
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=400, detail="CSV values do not match the selected dataset schema") from error
    record_event(db, user, "upload_dataset", f"{dataset}; rows={len(rows)}")
    return {"dataset": dataset, "rows": len(rows)}


@router.get("/privacy-utility-report")
def privacy_utility_report(db: Session = Depends(get_db), user: User = Depends(admin_only)) -> list[dict]:
    """Return true and private CGPA estimates for the privacy utility chart."""
    values = [row.cgpa for row in db.query(Student).all()]
    record_event(db, user, "privacy_utility_report", f"rows={len(values)}")
    return utility_curve(values)


@router.get("/ml/preprocessing")
def ml_preprocessing(db: Session = Depends(get_db), user: User = Depends(admin_only)) -> dict:
    """Report the cleaning and normalisation applied before the privacy layer."""
    clean, report = ml_service.clean_frame(db)
    record_event(db, user, "ml_preprocessing", f"rows={report['rows_out']}")
    return report


@router.post("/ml/train", status_code=201)
def ml_train(body: MlTrainRequest, db: Session = Depends(get_db), user: User = Depends(admin_only)) -> dict:
    """Train and publish the differentially private dropout-risk model."""
    try:
        row = ml_service.publish_model(db, user, body.k, body.epsilon, body.seed)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    record_event(db, user, "ml_train", f"k={body.k}; epsilon={body.epsilon}; model_id={row.id}")
    return ml_service.model_summary(row)


@router.get("/ml/model")
def ml_model(db: Session = Depends(get_db), user: User = Depends(admin_only)) -> dict:
    """Describe the currently published risk model."""
    row = ml_service.latest_model(db)
    if row is None:
        raise HTTPException(status_code=404, detail="No risk model has been trained yet")
    return ml_service.model_summary(row)


@router.get("/ml/privacy-utility")
def ml_privacy_utility(db: Session = Depends(get_db), user: User = Depends(admin_only)) -> dict:
    """Sweep k and epsilon and report model accuracy plus a recommended operating point."""
    clean, _ = ml_service.clean_frame(db)
    if len(clean) < 60:
        raise HTTPException(status_code=422, detail="At least 60 student records are needed")
    result = ml_engine.privacy_utility_sweep(clean)
    record_event(db, user, "ml_privacy_utility", f"points={len(result['points'])}")
    return result


@router.get("/ml/insights")
def ml_insights(epsilon: float = 2.0, db: Session = Depends(get_db), user: User = Depends(admin_only)) -> dict:
    """Institution-wide noisy semester trends, risk counts and resource plan."""
    if not 0 < epsilon <= 50:
        raise HTTPException(status_code=422, detail="epsilon must be in (0, 50]")
    row = ml_service.latest_model(db)
    if row is None:
        raise HTTPException(status_code=404, detail="No risk model has been trained yet")
    result = ml_service.scoped_insights(db, row, None, epsilon)
    record_event(db, user, "ml_insights", f"institution; epsilon={epsilon}")
    return result
