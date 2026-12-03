import sys
from collections.abc import Generator
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from app.main import app
from app.database import Base, get_db
from app.models import AuditLog, User, Student, Mark, Attendance, LmsActivity, Placement, PrivacySetting
from app.security import hash_password, verify_password
from app.routers.admin import ensure_admin_can_be_deleted
from fastapi import HTTPException

@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    """Provide an isolated in-memory database and FastAPI test client."""
    engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    TestingSession=sessionmaker(bind=engine,autoflush=False,autocommit=False)
    Base.metadata.create_all(engine)
    db=TestingSession()
    students=[]
    for i in range(6):
        s=Student(usn=f"MCA{i}",name=f"Demo Student {i}",email=f"s{i}@demo.test",phone="5550000",gender="F",age=20+i%2,department="MCA",semester=1,pincode="560001",cgpa=7+i*.1)
        db.add(s);db.flush();students.append(s)
        db.add(Mark(student_id=s.id,subject="Privacy",semester=1,marks=70+i,max_marks=100))
        db.add(Attendance(student_id=s.id,subject="Privacy",percentage=90))
    db.add(LmsActivity(student_id=students[0].id, study_hours=8, lms_logins=5, assignment_pct=90))
    db.add(Placement(student_id=students[0].id, company="Example", package_lpa=8, status="Placed"))
    db.add(Student(usn="CSE0",name="Other Dept",email="other@demo.test",phone="5551111",gender="M",age=21,department="CSE",semester=1,pincode="570001",cgpa=8))
    db.add_all([User(username="admin",email="admin@demo.test",password_hash=hash_password("Admin@123"),role="admin"),User(username="staff",email="staff@demo.test",password_hash=hash_password("Staff@123"),role="staff",department="MCA"),User(username="student",email=students[0].email,password_hash=hash_password("Student@123"),role="student",department="MCA",student_id=students[0].id)])
    db.add(PrivacySetting(k_value=2,default_epsilon=1,max_epsilon_staff=2,daily_budget=2));db.commit();db.close()
    def override_db() -> Generator[Session, None, None]:
        """Supply a test session for each API dependency resolution."""
        session=TestingSession()
        try: yield session
        finally: session.close()
    app.dependency_overrides[get_db]=override_db
    app.state.test_session_factory = TestingSession
    with TestClient(app) as c: yield c
    app.dependency_overrides.clear();del app.state.test_session_factory;Base.metadata.drop_all(engine);engine.dispose()

def token(client: TestClient, username: str, password: str) -> dict[str, str]:
    """Authenticate a fixture account and return its bearer header."""
    r=client.post("/api/auth/login",json={"username":username,"password":password})
    assert r.status_code==200
    return {"Authorization":"Bearer "+r.json()["access_token"]}

def test_wrong_password_and_role_access(client: TestClient) -> None:
    """Reject invalid credentials and prevent cross-role route access."""
    assert client.post("/api/auth/login",json={"username":"admin","password":"bad"}).status_code==401
    student=token(client,"student","Student@123")
    assert client.get("/api/admin/users",headers=student).status_code==403
    assert client.get("/api/staff/analytics/overview",headers=student).status_code==403

def test_student_sees_only_linked_records(client: TestClient) -> None:
    """Limit student record endpoints to their linked profile identifier."""
    headers=token(client,"student","Student@123")
    assert len(client.get("/api/student/my-marks",headers=headers).json())==1
    assert client.get("/api/student/me",headers=headers).json()["usn"]=="MCA0"

def test_staff_data_is_department_scoped_and_has_no_identifiers(client: TestClient) -> None:
    """Ensure staff responses exclude identifiers and other departments."""
    headers=token(client,"staff","Staff@123")
    data=client.get("/api/staff/anonymized-students",headers=headers).json()["rows"]
    assert data and all(row["department"]=="MCA" for row in data)
    forbidden={"name","usn","email","phone","id"}
    assert all(not forbidden.intersection(row) for row in data)
    assert client.get("/api/admin/raw/students",headers=headers).status_code==403

def test_staff_daily_privacy_budget_is_enforced(client: TestClient) -> None:
    """Stop protected aggregate queries once the daily epsilon limit is spent."""
    headers=token(client,"staff","Staff@123")
    assert client.get("/api/staff/analytics/overview?epsilon=1",headers=headers).status_code==200
    assert client.get("/api/staff/analytics/overview?epsilon=1",headers=headers).status_code==200
    assert client.get("/api/staff/analytics/overview?epsilon=1",headers=headers).status_code==429


def test_admin_can_create_student_with_linked_login(client: TestClient) -> None:
    """Create a student profile and its student account through the admin-only route."""
    headers = token(client, "admin", "Admin@123")
    payload = {
        "usn": "MCA999", "name": "New Student", "email": "new.student@demo.test",
        "phone": "5559999", "gender": "Other", "age": 20, "department": "MCA",
        "semester": 2, "pincode": "560099", "cgpa": 7.4,
        "username": "new_student", "password": "Student@123",
    }
    created = client.post("/api/admin/students", headers=headers, json=payload)
    assert created.status_code == 201
    assert created.json()["account"]["student_id"] == created.json()["student"]["id"]
    response_text = str(created.json()).lower()
    assert "password" not in response_text
    assert "password_hash" not in response_text
    with app.state.test_session_factory() as db:
        account = db.query(User).filter_by(username=created.json()["account"]["username"]).one()
        assert account.username == payload["username"]
        stored_hash = account.password_hash
        assert stored_hash != payload["password"]
    student_headers = token(client, "new_student", "Student@123")
    assert client.get("/api/student/me", headers=student_headers).status_code == 200
    logs = client.get("/api/admin/audit-logs", headers=headers).json()
    assert all("Student@123" not in str(row).lower() and stored_hash not in str(row) for row in logs)
    assert all("password" not in str(row).lower() and "password_hash" not in str(row).lower() for row in logs)


def test_only_admin_can_create_staff_or_student(client: TestClient) -> None:
    """Protect both account creation endpoints from staff and student accounts."""
    student_payload = {"usn": "MCA888", "name": "New Student", "email": "new888@demo.test",
        "phone": "5558888", "gender": "Other", "age": 20, "department": "MCA",
        "semester": 2, "pincode": "560088", "cgpa": 7.4,
        "username": "new_student_888", "password": "Student@888"}
    staff_payload = {"username": "new_staff", "email": "new.staff@demo.test",
        "password": "Staff@888", "department": "MCA", "role": "staff"}
    for role, password in (("staff", "Staff@123"), ("student", "Student@123")):
        headers = token(client, role, password)
        assert client.post("/api/admin/users", headers=headers, json=staff_payload).status_code == 403
        assert client.post("/api/admin/students", headers=headers, json=student_payload).status_code == 403


def test_admin_can_create_staff_without_exposing_or_auditing_password(client: TestClient) -> None:
    """Return safe staff account data and store no submitted password in audit details."""
    admin = token(client, "admin", "Admin@123")
    password = "Staff@Created888"
    created = client.post("/api/admin/users", headers=admin, json={"username": "created_staff",
        "email": "created.staff@demo.test", "password": password, "department": "MCA", "role": "staff"})
    assert created.status_code == 201
    response_text = str(created.json()).lower()
    assert "password" not in response_text
    assert "password_hash" not in response_text
    with app.state.test_session_factory() as db:
        account = db.query(User).filter_by(username=created.json()["username"]).one()
        assert account.username == "created_staff"
        stored_hash = account.password_hash
        assert stored_hash != password
    assert client.get("/api/staff/analytics/overview", headers=token(client, "created_staff", password)).status_code == 200
    logs = client.get("/api/admin/audit-logs", headers=admin).json()
    assert all(password not in str(row) and stored_hash not in str(row) for row in logs)
    assert all("password" not in str(row).lower() and "password_hash" not in str(row).lower() for row in logs)


def test_weak_password_error_does_not_echo_password(client: TestClient) -> None:
    """Explain the minimum password rule without returning submitted password text."""
    admin = token(client, "admin", "Admin@123")
    weak_password = "weak123"
    response = client.post("/api/admin/users", headers=admin, json={"username": "weak_staff",
        "email": "weak.staff@demo.test", "password": weak_password, "role": "staff"})
    assert response.status_code == 422
    assert "8 characters" in str(response.json())
    assert weak_password not in response.text


def test_admin_directory_filters_and_pagination(client: TestClient) -> None:
    """Filter account and student directories and return stable total counts."""
    admin = token(client, "admin", "Admin@123")
    users = client.get("/api/admin/users?role=staff&department=MCA&is_active=true&q=TAFF", headers=admin)
    assert users.status_code == 200
    assert [row["username"] for row in users.json()] == ["staff"]
    assert users.headers["X-Total-Count"] == "1"
    students = client.get("/api/admin/students?q=demo%20student%202&department=MCA&semester=1"
                         "&gender=F&min_cgpa=7.2&max_cgpa=7.5", headers=admin)
    assert students.status_code == 200
    assert [row["usn"] for row in students.json()] == ["MCA2"]
    assert students.headers["X-Total-Count"] == "1"
    first_page = client.get("/api/admin/users?limit=1", headers=admin)
    second_page = client.get("/api/admin/users?skip=1&limit=1", headers=admin)
    assert len(first_page.json()) == len(second_page.json()) == 1
    assert first_page.json()[0]["id"] != second_page.json()[0]["id"]
    assert first_page.headers["X-Total-Count"] == "3"


def test_admin_student_directory_and_delete_routes_are_protected(client: TestClient) -> None:
    """Keep full student details and permanent delete endpoints admin-only."""
    assert client.get("/api/admin/students").status_code == 401
    assert client.delete("/api/admin/students/1").status_code == 401
    assert client.delete("/api/admin/users/2/permanent").status_code == 401
    for username, password in (("staff", "Staff@123"), ("student", "Student@123")):
        headers = token(client, username, password)
        assert client.get("/api/admin/students", headers=headers).status_code == 403
        assert client.delete("/api/admin/students/1", headers=headers).status_code == 403
        assert client.delete("/api/admin/users/2/permanent", headers=headers).status_code == 403


def test_admin_delete_student_removes_linked_data_and_audits_only_safe_fields(client: TestClient) -> None:
    """Delete all dependent records atomically and retain a minimal audit entry."""
    admin = token(client, "admin", "Admin@123")
    response = client.delete("/api/admin/students/1", headers=admin)
    assert response.status_code == 204
    assert client.post("/api/auth/login", json={"username": "student", "password": "Student@123"}).status_code == 401
    session = client.app.state.test_session_factory()
    try:
        assert session.get(Student, 1) is None
        assert session.query(User).filter_by(username="student").count() == 0
        assert session.query(Mark).filter_by(student_id=1).count() == 0
        assert session.query(Attendance).filter_by(student_id=1).count() == 0
        assert session.query(Placement).filter_by(student_id=1).count() == 0
        assert session.query(LmsActivity).filter_by(student_id=1).count() == 0
    finally:
        session.close()
    logs = client.get("/api/admin/audit-logs", headers=admin).json()
    delete_log = next(row for row in logs if row["action"] == "delete_student")
    assert "MCA0" in delete_log["details"] and "MCA" in delete_log["details"]
    for personal in ("Demo Student 0", "s0@demo.test", "5550000"):
        assert personal not in delete_log["details"]


def test_permanent_user_delete_safeguards_and_preserves_audit_history(client: TestClient) -> None:
    """Prevent self/last-admin deletion and preserve the target's earlier audit rows."""
    admin = token(client, "admin", "Admin@123")
    self_delete = client.delete("/api/admin/users/1/permanent", headers=admin)
    assert self_delete.status_code == 409
    create_admin = client.post("/api/admin/users", headers=admin, json={"username": "second_admin",
        "email": "second.admin@demo.test", "password": "SecondAdmin@123", "role": "admin"})
    assert create_admin.status_code == 201
    second_id = create_admin.json()["id"]
    target_login = token(client, "second_admin", "SecondAdmin@123")
    created_audit_count = len(client.get("/api/admin/audit-logs", headers=admin).json())
    deleted = client.delete(f"/api/admin/users/{second_id}/permanent", headers=admin)
    assert deleted.status_code == 204
    assert client.post("/api/auth/login", json={"username": "second_admin", "password": "SecondAdmin@123"}).status_code == 401
    logs = client.get("/api/admin/audit-logs", headers=admin).json()
    assert len(logs) >= created_audit_count
    assert any(row["action"] == "delete_user" and "username=second_admin" in row["details"] for row in logs)
    session = client.app.state.test_session_factory()
    try:
        target = session.get(User, 1)
        with pytest.raises(HTTPException) as failure:
            ensure_admin_can_be_deleted(target, session.get(User, second_id) or User(id=second_id), session)
        assert failure.value.status_code == 409
        assert "last active admin" in failure.value.detail.lower()
    finally:
        session.close()
    assert target_login


def test_staff_can_update_own_department_academic_records(client: TestClient) -> None:
    """Allow staff updates within their department and reject another department."""
    headers = token(client, "staff", "Staff@123")
    students = client.get("/api/staff/students/manage", headers=headers).json()
    assert len(students) == 6
    student_id = students[0]["id"]
    updated = client.put(f"/api/staff/students/{student_id}", headers=headers,
                         json={"semester": 2, "cgpa": 8.2})
    assert updated.status_code == 200
    assert updated.json()["cgpa"] == 8.2
    persisted_student = next(row for row in client.get(
        "/api/staff/students/manage", headers=headers).json() if row["id"] == student_id)
    assert persisted_student["semester"] == 2
    assert persisted_student["cgpa"] == 8.2
    marks = client.get(f"/api/staff/students/{student_id}/marks", headers=headers).json()
    changed_mark = client.put(f"/api/staff/marks/{marks[0]['id']}", headers=headers,
                              json={"marks": 88, "max_marks": 100})
    assert changed_mark.status_code == 200
    persisted_marks = client.get(f"/api/staff/students/{student_id}/marks", headers=headers).json()
    assert next(row for row in persisted_marks if row["id"] == marks[0]["id"])["marks"] == 88
    attendance = client.get(f"/api/staff/students/{student_id}/attendance", headers=headers).json()
    changed_attendance = client.put(f"/api/staff/attendance/{attendance[0]['id']}", headers=headers,
                                    json={"percentage": 94})
    assert changed_attendance.status_code == 200
    persisted_attendance = client.get(
        f"/api/staff/students/{student_id}/attendance", headers=headers).json()
    assert next(row for row in persisted_attendance if row["id"] == attendance[0]["id"])["percentage"] == 94
    assert client.get("/api/staff/students/7/marks", headers=headers).status_code == 404


def test_staff_department_summary_pass_rule_and_update(client: TestClient) -> None:
    """Count passed, failed and unmarked students using the 40 percent rule."""
    session = client.app.state.test_session_factory()
    try:
        failing = Student(usn="MCA_FAIL", name="Failing Student", email="fail@demo.test", phone="5552222",
            gender="F", age=21, department="MCA", semester=2, pincode="560002", cgpa=6)
        unmarked = Student(usn="MCA_NONE", name="Unmarked Student", email="none@demo.test", phone="5553333",
            gender="F", age=20, department="MCA", semester=2, pincode="560003", cgpa=6)
        session.add_all([failing, unmarked]); session.flush()
        session.add_all([
            Mark(student_id=failing.id, subject="Algebra", semester=2, marks=39, max_marks=100),
            Mark(student_id=failing.id, subject="Writing", semester=2, marks=90, max_marks=100),
            User(username="cse_staff", email="cse.staff@demo.test", password_hash=hash_password("CseStaff@123"),
                 role="staff", department="CSE"),
        ])
        session.commit()
        failing_id = failing.id
    finally:
        session.close()

    staff = token(client, "staff", "Staff@123")
    summary = client.get("/api/staff/summary", headers=staff)
    assert summary.status_code == 200
    assert summary.json() == {"department": "MCA", "total_students": 8, "passed": 6,
                              "failed": 1, "no_marks_yet": 1, "passing_percentage": 85.7}
    changed = client.put(f"/api/staff/students/{failing_id}/subjects/Algebra", headers=staff,
                         json={"marks": 40, "max_marks": 100})
    assert changed.status_code == 200
    refreshed = client.get("/api/staff/summary", headers=staff).json()
    assert refreshed["passed"] == 7
    assert refreshed["failed"] == 0
    assert refreshed["no_marks_yet"] == 1
    assert refreshed["passing_percentage"] == 100.0

    cse = token(client, "cse_staff", "CseStaff@123")
    cse_summary = client.get("/api/staff/summary", headers=cse).json()
    assert cse_summary["total_students"] == 1
    assert cse_summary["no_marks_yet"] == 1
    assert cse_summary["passing_percentage"] is None


def test_staff_subject_crud_validation_scope_and_audit(client: TestClient) -> None:
    """Edit/add/remove subject records, validate values, scope access, and audit safely."""
    staff = token(client, "staff", "Staff@123")
    student_id = 1
    initial = client.get(f"/api/staff/students/{student_id}/subjects", headers=staff)
    assert initial.status_code == 200
    assert initial.json()[0] == {"subject": "Privacy", "marks": 70.0, "max_marks": 100.0, "attendance": 90.0}

    updated = client.put(f"/api/staff/students/{student_id}/subjects/Privacy", headers=staff,
                         json={"marks": 75, "max_marks": 100, "attendance": 92})
    assert updated.status_code == 200
    assert updated.json()["marks"] == 75
    assert updated.json()["attendance"] == 92
    assert client.put(f"/api/staff/students/{student_id}/subjects/Privacy", headers=staff,
                      json={"marks": 101, "max_marks": 100}).status_code == 422
    assert client.put(f"/api/staff/students/{student_id}/subjects/Privacy", headers=staff,
                      json={"attendance": 101}).status_code == 422
    assert client.put(f"/api/staff/students/{student_id}/subjects/Privacy", headers=staff, json={}).status_code == 422

    added = client.post(f"/api/staff/students/{student_id}/subjects", headers=staff,
                        json={"subject": "Databases", "marks": 80, "attendance": 95})
    assert added.status_code == 201
    assert added.json()["max_marks"] == 100
    assert client.post(f"/api/staff/students/{student_id}/subjects", headers=staff,
                       json={"subject": "databases", "marks": 80, "attendance": 95}).status_code == 409
    assert client.post(f"/api/staff/students/{student_id}/subjects", headers=staff,
                       json={"subject": "Bad Range", "marks": 101, "max_marks": 100, "attendance": 95}).status_code == 422
    assert client.post(f"/api/staff/students/{student_id}/subjects", headers=staff,
                       json={"subject": "Bad Attendance", "marks": 80, "attendance": 101}).status_code == 422

    session = client.app.state.test_session_factory()
    try:
        session.add(Attendance(student_id=student_id, subject="AttendanceOnly", percentage=88))
        session.add(Mark(student_id=student_id, subject="MarkOnly", semester=1, marks=60, max_marks=100))
        session.commit()
    finally:
        session.close()
    assert client.put(f"/api/staff/students/{student_id}/subjects/AttendanceOnly", headers=staff,
                      json={"marks": 50, "max_marks": 60}).status_code == 200
    assert client.put(f"/api/staff/students/{student_id}/subjects/MarkOnly", headers=staff,
                      json={"attendance": 80}).status_code == 200
    subjects = {row["subject"]: row for row in client.get(
        f"/api/staff/students/{student_id}/subjects", headers=staff).json()}
    assert subjects["AttendanceOnly"]["marks"] == 50
    assert subjects["AttendanceOnly"]["attendance"] == 88
    assert subjects["MarkOnly"]["attendance"] == 80

    assert client.delete(f"/api/staff/students/{student_id}/subjects/Databases", headers=staff).status_code == 204
    assert "Databases" not in {row["subject"] for row in client.get(
        f"/api/staff/students/{student_id}/subjects", headers=staff).json()}
    assert client.get("/api/staff/students/7/subjects", headers=staff).status_code == 404
    assert client.put("/api/staff/students/7/subjects/Privacy", headers=staff,
                      json={"marks": 50}).status_code == 404
    assert client.post("/api/staff/students/7/subjects", headers=staff,
                       json={"subject": "Other Dept", "marks": 80, "attendance": 90}).status_code == 404
    assert client.delete("/api/staff/students/7/subjects/Privacy", headers=staff).status_code == 404

    admin = token(client, "admin", "Admin@123")
    student = token(client, "student", "Student@123")
    for headers in (admin, student):
        assert client.get("/api/staff/summary", headers=headers).status_code == 403
        assert client.get(f"/api/staff/students/{student_id}/subjects", headers=headers).status_code == 403
        assert client.put(f"/api/staff/students/{student_id}/subjects/Privacy", headers=headers,
                          json={"marks": 60}).status_code == 403
        assert client.post(f"/api/staff/students/{student_id}/subjects", headers=headers,
                           json={"subject": "Blocked", "marks": 60, "attendance": 80}).status_code == 403
        assert client.delete(f"/api/staff/students/{student_id}/subjects/Privacy", headers=headers).status_code == 403
    assert client.get("/api/staff/summary").status_code == 401

    logs = client.app.state.test_session_factory()
    try:
        entries = logs.query(AuditLog).filter(AuditLog.action.in_(
            ["update_student_subject", "add_student_subject", "delete_student_subject"])).all()
        assert entries
        assert all("MCA0" in entry.details and "subject=" in entry.details for entry in entries)
        assert all("Demo Student 0" not in entry.details and "s0@demo.test" not in entry.details
                   and "5550000" not in entry.details for entry in entries)
    finally:
        logs.close()


def test_admin_staff_and_student_login_lists_filter_and_paginate(client: TestClient) -> None:
    """Return filtered credential metadata without passwords or password hashes."""
    admin = token(client, "admin", "Admin@123")
    staff_rows = client.get("/api/admin/staff-logins?q=TAFF&department=MCA&is_active=true&limit=1",
                            headers=admin)
    assert staff_rows.status_code == 200
    assert len(staff_rows.json()) == 1
    assert staff_rows.json()[0]["username"] == "staff"
    assert staff_rows.headers["X-Total-Count"] == "1"
    assert "password" not in staff_rows.text.lower()

    student_rows = client.get("/api/admin/student-logins?q=demo%20student%200&department=MCA"
                              "&is_active=true&limit=1", headers=admin)
    assert student_rows.status_code == 200
    assert student_rows.json()[0]["username"] == "student"
    assert student_rows.json()[0]["name"] == "Demo Student 0"
    assert student_rows.json()[0]["usn"] == "MCA0"
    assert student_rows.headers["X-Total-Count"] == "1"
    assert "password" not in student_rows.text.lower()
    assert client.get("/api/admin/staff-logins").status_code == 401
    assert client.get("/api/admin/student-logins").status_code == 401
    for username, password in (("staff", "Staff@123"), ("student", "Student@123")):
        headers = token(client, username, password)
        assert client.get("/api/admin/staff-logins", headers=headers).status_code == 403
        assert client.get("/api/admin/student-logins", headers=headers).status_code == 403


def test_admin_password_reset_accepts_typed_password_and_audits_safely(client: TestClient) -> None:
    """Set typed staff and student credentials and never disclose or audit plaintext."""
    admin = token(client, "admin", "Admin@123")
    staff = token(client, "staff", "Staff@123")
    student = token(client, "student", "Student@123")
    for user_id, username, old_password, role in (
        (2, "staff", "Staff@123", "staff"), (3, "student", "Student@123", "student"),
    ):
        password = "TypedPass123"
        response = client.post(f"/api/admin/users/{user_id}/reset-password", headers=admin,
                               json={"new_password": password, "confirm_password": password})
        assert response.status_code == 200
        assert set(response.json()) == {"username"}
        assert response.json()["username"] == username
        assert client.post("/api/auth/login", json={"username": username, "password": old_password}).status_code == 401
        assert client.post("/api/auth/login", json={"username": username,
                            "password": password}).status_code == 200
        session = client.app.state.test_session_factory()
        try:
            account = session.get(User, user_id)
            assert account.password_hash != password
            assert verify_password(password, account.password_hash)
        finally:
            session.close()
        logs = client.get("/api/admin/audit-logs", headers=admin).json()
        entry = next(row for row in logs if row["action"] == "password_reset" and
                     f"username={username}" in row["details"])
        assert f"role={role}" in entry["details"]
        assert password not in entry["details"]
        assert password not in response.text

    assert client.post("/api/admin/users/1/reset-password", headers=admin).status_code == 403
    assert client.post("/api/admin/users/999/reset-password", headers=admin).status_code == 404
    assert client.post("/api/admin/users/2/reset-password").status_code == 401
    assert client.post("/api/admin/users/2/reset-password", headers=staff).status_code == 403
    assert client.post("/api/admin/users/3/reset-password", headers=student).status_code == 403

    endpoint = "/api/admin/users/3/reset-password"
    for payload in (
        {"new_password": "TypedPass123", "confirm_password": "Different123"},
        {"new_password": "weak", "confirm_password": "weak"},
        {"new_password": "student", "confirm_password": "student"},
        {"new_password": "MCA0", "confirm_password": "MCA0"},
    ):
        assert client.post(endpoint, headers=admin, json=payload).status_code == 422


def test_ml_endpoints_are_role_protected_and_need_a_published_model(client: TestClient) -> None:
    """Students cannot use ML routes; staff wait for an admin model; tiny data cannot train."""
    student = token(client, "student", "Student@123")
    assert client.get("/api/staff/ml/insights", headers=student).status_code == 403
    assert client.post("/api/admin/ml/train", headers=student, json={"k": 5, "epsilon": 2}).status_code == 403
    staff = token(client, "staff", "Staff@123")
    assert client.get("/api/staff/ml/insights?epsilon=1", headers=staff).status_code == 409
    assert client.post("/api/admin/ml/train", headers=staff, json={"k": 5, "epsilon": 2}).status_code == 403
    admin = token(client, "admin", "Admin@123")
    assert client.get("/api/admin/ml/model", headers=admin).status_code == 404
    assert client.post("/api/admin/ml/train", headers=admin, json={"k": 5, "epsilon": 2}).status_code == 422
