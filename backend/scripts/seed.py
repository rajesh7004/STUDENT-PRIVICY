"""Idempotently seed the local database with synthetic university data."""

import random

from faker import Faker
from sqlalchemy.orm import Session

from app.database import SessionLocal, initialize_schema
from app.models import Attendance, LmsActivity, Mark, Placement, PrivacySetting, Student, User
from app.security import hash_password

fake = Faker()
DEPARTMENTS = ("MCA", "MBA", "CSE", "ISE")
SUBJECTS = ("Data Science", "Statistics", "Networks", "Databases", "Security")


def add_students(db: Session) -> list[Student]:
    """Create 300 student profiles and their synthetic academic records once."""
    if db.query(Student).count():
        return db.query(Student).all()
    random.seed(27)
    Faker.seed(27)
    students = []
    for index in range(300):
        student = make_student(index)
        db.add(student)
        db.flush()
        add_academic_records(db, student)
        students.append(student)
    db.flush()
    return students


def make_student(index: int) -> Student:
    """Build one synthetic profile without using real personal information."""
    return Student(
        usn=f"UNI{index + 1:04d}", name=fake.name(), email=fake.unique.email(),
        phone=fake.numerify("##########"), gender=random.choice(("F", "M")),
        age=random.randint(18, 26), department=DEPARTMENTS[index % len(DEPARTMENTS)],
        semester=random.randint(1, 6), pincode=fake.postcode()[:6],
        cgpa=round(random.uniform(4.0, 10.0), 2),
    )


def add_academic_records(db: Session, student: Student) -> None:
    """Attach five subject marks and attendance rows plus optional placement."""
    for subject in SUBJECTS:
        db.add(Mark(student_id=student.id, subject=subject, semester=student.semester,
                    marks=round(random.uniform(25, 100), 1), max_marks=100))
        db.add(Attendance(student_id=student.id, subject=subject,
                          percentage=round(random.uniform(45, 100), 1)))
    if random.random() < 0.6:
        db.add(Placement(student_id=student.id, company=random.choice(("Acme", "Northstar", "Globex")),
                         package_lpa=round(random.uniform(3, 24), 1), status="Placed"))


def add_lms_activity(db: Session) -> None:
    """Give every student an LMS engagement row correlated with their academics."""
    random.seed(91)
    existing = {row.student_id for row in db.query(LmsActivity.student_id).all()}
    for student in db.query(Student).all():
        if student.id in existing:
            continue
        marks = [m.marks for m in db.query(Mark).filter_by(student_id=student.id).all()] or [60]
        attendance = [a.percentage for a in db.query(Attendance).filter_by(student_id=student.id).all()] or [70]
        avg_marks, avg_att = sum(marks) / len(marks), sum(attendance) / len(attendance)
        db.add(LmsActivity(
            student_id=student.id,
            study_hours=round(min(40, max(0, 6 + (avg_marks - 45) * 0.12 + random.gauss(0, 3))), 1),
            lms_logins=round(min(30, max(0, 2 + (avg_att - 45) * 0.12 + random.gauss(0, 2))), 1),
            assignment_pct=round(min(100, max(0, avg_marks + random.gauss(0, 10))), 1)))
    db.flush()


def add_student_accounts(db: Session, students: list[Student]) -> None:
    """Ensure every generated student has a matching demonstration login."""
    for index, student in enumerate(students, start=1):
        username = f"student{index}"
        if db.query(User).filter_by(username=username).first() is None:
            account_email = f"student{index}@university.demo"
            if db.query(User).filter_by(email=account_email).first() is not None:
                continue
            db.add(User(username=username, email=account_email,
                        password_hash=hash_password("Student@123"), role="student",
                        department=student.department, student_id=student.id))


def add_demo_accounts(db: Session) -> None:
    """Ensure administrator and MCA staff accounts exist without resetting passwords."""
    accounts = (("admin", "admin@university.demo", "Admin@123", "admin", None),
                ("staff_mca", "staff@university.demo", "Staff@123", "staff", "MCA"))
    for username, email, password, role, department in accounts:
        if db.query(User).filter_by(username=username).first() is None:
            db.add(User(username=username, email=email, password_hash=hash_password(password),
                        role=role, department=department))


def add_default_settings(db: Session) -> None:
    """Install conservative privacy limits when no admin configuration exists."""
    if db.query(PrivacySetting).first() is None:
        db.add(PrivacySetting(k_value=5, default_epsilon=1.0,
                              max_epsilon_staff=2.0, daily_budget=20.0))


def seed_database() -> None:
    """Create tables and commit synthetic data and demo accounts safely."""
    initialize_schema()
    with SessionLocal() as db:
        students = add_students(db)
        add_lms_activity(db)
        add_student_accounts(db, students)
        add_demo_accounts(db)
        add_default_settings(db)
        db.commit()


if __name__ == "__main__":
    seed_database()
    print("Demo credentials: admin / Admin@123; staff_mca / Staff@123; student1 / Student@123")
