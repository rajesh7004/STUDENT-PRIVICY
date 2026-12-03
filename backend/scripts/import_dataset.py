"""Import university CSV files and create student portal accounts.

Run from the backend directory, for example:
    python -m scripts.import_dataset --folder data/university_500 --password "Welcome@123"
    python -m scripts.import_dataset --folder data/university_500 --credentials credentials.csv

Passwords are accepted only from one of those command-line inputs. They are
validated and hashed before storage; they are never printed or generated.
"""

import argparse
import csv
import math
import sys
from pathlib import Path
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from app.database import SessionLocal, initialize_schema
from app.models import Attendance, LmsActivity, Mark, Placement, Student, User
from app.security import hash_password


STUDENT_COLUMNS = (
    "usn", "name", "email", "phone", "gender", "age", "department",
    "semester", "pincode", "cgpa",
)
MARK_COLUMNS = ("usn", "subject", "semester", "marks", "max_marks")
ATTENDANCE_COLUMNS = ("usn", "subject", "percentage")
LMS_COLUMNS = ("usn", "study_hours", "lms_logins", "assignment_pct")
PLACEMENT_COLUMNS = ("usn", "company", "package_lpa", "status")
CREDENTIAL_COLUMNS = ("usn", "password")


def read_csv(path: Path, required_columns: tuple[str, ...]) -> list[dict[str, str]]:
    """Read a UTF-8 CSV, checking its header and reporting source line numbers."""
    if not path.is_file():
        raise ValueError(f"Required file not found: {path}")
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            if reader.fieldnames is None:
                raise ValueError(f"{path} is empty or has no CSV header")
            headers = [header.strip().lower() if header else "" for header in reader.fieldnames]
            if len(headers) != len(set(headers)):
                raise ValueError(f"{path} contains duplicate column names")
            missing = [column for column in required_columns if column not in headers]
            if missing:
                raise ValueError(f"{path} is missing required columns: {', '.join(missing)}")

            rows = []
            for line_number, raw in enumerate(reader, start=2):
                if raw.get(None):
                    raise ValueError(f"{path}, line {line_number}: too many CSV fields")
                row = {
                    headers[index]: (value or "").strip()
                    for index, value in enumerate(raw.values())
                    if index < len(headers)
                }
                if not any(row.values()):
                    continue
                if any(not row.get(column) for column in required_columns):
                    raise ValueError(f"{path}, line {line_number}: required values cannot be blank")
                row["_line"] = str(line_number)
                rows.append(row)
            return rows
    except (OSError, UnicodeError, csv.Error) as error:
        raise ValueError(f"Could not read {path}: {error}") from error


def value_error(path: Path, row: dict[str, str], message: str) -> ValueError:
    return ValueError(f"{path}, line {row['_line']}: {message}")


def parse_int(path: Path, row: dict[str, str], column: str, minimum: int, maximum: int) -> int:
    try:
        value = int(row[column])
    except ValueError as error:
        raise value_error(path, row, f"{column} must be an integer") from error
    if not minimum <= value <= maximum:
        raise value_error(path, row, f"{column} must be between {minimum} and {maximum}")
    return value


def parse_float(path: Path, row: dict[str, str], column: str,
                minimum: float = 0, maximum: float | None = None) -> float:
    try:
        value = float(row[column])
    except ValueError as error:
        raise value_error(path, row, f"{column} must be a number") from error
    if not math.isfinite(value) or value < minimum or (maximum is not None and value > maximum):
        bound = f"between {minimum} and {maximum}" if maximum is not None else f"at least {minimum}"
        raise value_error(path, row, f"{column} must be {bound}")
    return value


def check_length(path: Path, row: dict[str, str], column: str, maximum: int) -> None:
    if len(row[column]) > maximum:
        raise value_error(path, row, f"{column} must be at most {maximum} characters")


def credentials_path(folder: Path, requested: Path) -> Path:
    """Resolve credentials relative to the dataset folder first, then cwd."""
    if requested.is_absolute():
        return requested
    in_folder = folder / requested
    return in_folder if in_folder.is_file() else requested


def validate_password(password: str, usn: str) -> None:
    """Apply the same minimum password policy used by the account API."""
    if len(password) < 8:
        raise ValueError(f"Password for USN {usn} must be at least 8 characters")
    if len(password.encode("utf-8")) > 72:
        raise ValueError(f"Password for USN {usn} exceeds bcrypt's 72-byte limit")
    if not any(char.isalpha() for char in password) or not any(char.isdigit() for char in password):
        raise ValueError(f"Password for USN {usn} must contain at least one letter and one digit")
    if password.casefold() == usn.casefold():
        raise ValueError(f"Password for USN {usn} cannot equal the USN")


def load_data(folder: Path, password: str | None,
              credentials_file: Path | None) -> tuple[list[dict[str, Any]], ...]:
    """Read, validate, and link all CSV data before opening a write transaction."""
    students_path = folder / "students.csv"
    marks_path = folder / "marks.csv"
    attendance_path = folder / "attendance.csv"
    lms_path = folder / "lms_activity.csv"
    placements_path = folder / "placements.csv"

    students = read_csv(students_path, STUDENT_COLUMNS)
    marks = read_csv(marks_path, MARK_COLUMNS)
    attendance = read_csv(attendance_path, ATTENDANCE_COLUMNS)
    lms = read_csv(lms_path, LMS_COLUMNS)
    placements = read_csv(placements_path, PLACEMENT_COLUMNS)

    student_by_usn: dict[str, dict[str, Any]] = {}
    for row in students:
        usn = row["usn"]
        if len(usn) < 3 or len(usn) > 40:
            raise value_error(students_path, row, "usn must be between 3 and 40 characters")
        key = usn.casefold()
        if key in student_by_usn:
            raise value_error(students_path, row, f"duplicate USN {usn}")
        for column, maximum in (("name", 120), ("email", 255), ("phone", 40),
                                ("gender", 20), ("department", 40), ("pincode", 20)):
            check_length(students_path, row, column, maximum)
        row.update({
            "age": parse_int(students_path, row, "age", 16, 100),
            "semester": parse_int(students_path, row, "semester", 1, 12),
            "cgpa": parse_float(students_path, row, "cgpa", 0, 10),
        })
        student_by_usn[key] = row

    if not students:
        raise ValueError(f"{students_path} contains no student rows")

    for path, rows in ((marks_path, marks), (attendance_path, attendance),
                       (lms_path, lms), (placements_path, placements)):
        for row in rows:
            if row["usn"].casefold() not in student_by_usn:
                raise value_error(path, row, f"USN {row['usn']} is not present in students.csv")

    mark_keys = set()
    for row in marks:
        check_length(marks_path, row, "subject", 120)
        semester = parse_int(marks_path, row, "semester", 1, 12)
        score = parse_float(marks_path, row, "marks")
        maximum = parse_float(marks_path, row, "max_marks")
        if maximum <= 0 or score > maximum:
            raise value_error(marks_path, row, "max_marks must be positive and marks cannot exceed it")
        key = (row["usn"].casefold(), row["subject"].casefold(), semester)
        if key in mark_keys:
            raise value_error(marks_path, row, "duplicate USN, subject, and semester combination")
        mark_keys.add(key)
        row.update(semester=semester, marks=score, max_marks=maximum)

    attendance_keys = set()
    for row in attendance:
        check_length(attendance_path, row, "subject", 120)
        percentage = parse_float(attendance_path, row, "percentage", 0, 100)
        key = (row["usn"].casefold(), row["subject"].casefold())
        if key in attendance_keys:
            raise value_error(attendance_path, row, "duplicate USN and subject combination")
        attendance_keys.add(key)
        row["percentage"] = percentage

    lms_keys = set()
    for row in lms:
        key = row["usn"].casefold()
        if key in lms_keys:
            raise value_error(lms_path, row, f"duplicate LMS activity row for USN {row['usn']}")
        lms_keys.add(key)
        row.update(
            study_hours=parse_float(lms_path, row, "study_hours"),
            lms_logins=parse_float(lms_path, row, "lms_logins"),
            assignment_pct=parse_float(lms_path, row, "assignment_pct", 0, 100),
        )

    for row in placements:
        check_length(placements_path, row, "company", 120)
        check_length(placements_path, row, "status", 40)
        row["package_lpa"] = parse_float(placements_path, row, "package_lpa")

    passwords: dict[str, str] = {}
    if credentials_file is not None:
        credential_rows = read_csv(credentials_file, CREDENTIAL_COLUMNS)
        for row in credential_rows:
            key = row["usn"].casefold()
            if key not in student_by_usn:
                raise value_error(credentials_file, row, f"USN {row['usn']} is not present in students.csv")
            if key in passwords:
                raise value_error(credentials_file, row, f"duplicate credentials entry for USN {row['usn']}")
            validate_password(row["password"], row["usn"])
            passwords[key] = row["password"]
        missing = [row["usn"] for row in students if row["usn"].casefold() not in passwords]
        if missing:
            sample = ", ".join(missing[:5])
            extra = "..." if len(missing) > 5 else ""
            raise ValueError(
                f"Credentials are missing passwords for {len(missing)} student(s): {sample}{extra}"
            )
    else:
        assert password is not None
        for row in students:
            validate_password(password, row["usn"])
            passwords[row["usn"].casefold()] = password

    return students, marks, attendance, lms, placements, passwords


def import_data(folder: Path, password: str | None,
                credentials_file: Path | None) -> dict[str, int]:
    """Import validated rows atomically; preserve passwords on existing accounts."""
    students, marks, attendance, lms, placements, passwords = load_data(
        folder, password, credentials_file
    )
    initialize_schema()
    counts = {"students": len(students), "accounts_created": 0, "marks": len(marks),
              "attendance": len(attendance), "lms_activity": len(lms),
              "placements": len(placements)}

    with SessionLocal() as db:
        with db.begin():
            existing_students = {
                row.usn.casefold(): row for row in db.query(Student).all()
            }
            existing_users = db.query(User).all()
            users_by_name = {row.username.casefold(): row for row in existing_users}
            users_by_email = {row.email.casefold(): row for row in existing_users}
            accounts_by_student = {
                row.student_id: row for row in existing_users if row.student_id is not None
            }
            imported_students: dict[str, Student] = {}

            for row in students:
                key = row["usn"].casefold()
                student = existing_students.get(key)
                values = {column: row[column] for column in STUDENT_COLUMNS}
                values["age"] = row["age"]
                values["semester"] = row["semester"]
                values["cgpa"] = row["cgpa"]
                if student is None:
                    student = Student(**values)
                    db.add(student)
                    db.flush()
                    existing_students[key] = student
                else:
                    for column, value in values.items():
                        setattr(student, column, value)
                imported_students[key] = student

                account = accounts_by_student.get(student.id)
                matching_name = users_by_name.get(row["usn"].casefold())
                matching_email = users_by_email.get(row["email"].casefold())
                for conflict in (matching_name, matching_email):
                    if conflict is not None and conflict is not account:
                        raise ValueError(
                            f"Cannot create the login for USN {row['usn']}: "
                            "its username or email is already used by another account"
                        )
                if account is not None:
                    if account.role != "student":
                        raise ValueError(f"USN {row['usn']} is linked to a non-student account")
                    # Keep an existing password; an import must not reset credentials silently.
                    old_username = account.username.casefold()
                    old_email = account.email.casefold()
                    users_by_name.pop(old_username, None)
                    users_by_email.pop(old_email, None)
                    account.username = row["usn"]
                    account.email = row["email"]
                    account.department = row["department"]
                    users_by_email[account.email.casefold()] = account
                    users_by_name[account.username.casefold()] = account
                else:
                    account = User(
                        username=row["usn"], email=row["email"],
                        password_hash=hash_password(passwords[key]), role="student",
                        department=row["department"], student_id=student.id,
                    )
                    db.add(account)
                    accounts_by_student[student.id] = account
                    users_by_name[account.username.casefold()] = account
                    users_by_email[account.email.casefold()] = account
                    counts["accounts_created"] += 1

            imported_ids = [student.id for student in imported_students.values()]
            db.query(Mark).filter(Mark.student_id.in_(imported_ids)).delete(synchronize_session=False)
            db.query(Attendance).filter(Attendance.student_id.in_(imported_ids)).delete(synchronize_session=False)
            db.query(LmsActivity).filter(LmsActivity.student_id.in_(imported_ids)).delete(synchronize_session=False)
            db.query(Placement).filter(Placement.student_id.in_(imported_ids)).delete(synchronize_session=False)

            db.add_all([
                Mark(student_id=imported_students[row["usn"].casefold()].id,
                     subject=row["subject"], semester=row["semester"],
                     marks=row["marks"], max_marks=row["max_marks"])
                for row in marks
            ])
            db.add_all([
                Attendance(student_id=imported_students[row["usn"].casefold()].id,
                           subject=row["subject"], percentage=row["percentage"])
                for row in attendance
            ])
            db.add_all([
                LmsActivity(student_id=imported_students[row["usn"].casefold()].id,
                            study_hours=row["study_hours"], lms_logins=row["lms_logins"],
                            assignment_pct=row["assignment_pct"])
                for row in lms
            ])
            db.add_all([
                Placement(student_id=imported_students[row["usn"].casefold()].id,
                          company=row["company"], package_lpa=row["package_lpa"],
                          status=row["status"])
                for row in placements
            ])

    return counts


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Import university CSV data and student logins.")
    parser.add_argument("--folder", type=Path, default=Path("data/university_500"),
                        help="folder containing students.csv and academic data CSVs")
    password_source = parser.add_mutually_exclusive_group()
    password_source.add_argument("--password", help="same initial password for every new student account")
    password_source.add_argument("--credentials", type=Path,
                                 help="CSV containing usn,password for each student; relative paths are "
                                      "resolved inside --folder first")
    args = parser.parse_args(argv)
    if not args.password and args.credentials is None:
        parser.error("provide either --password or --credentials; passwords are never generated")
    if args.credentials is not None:
        args.credentials = credentials_path(args.folder, args.credentials)
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        counts = import_data(args.folder, args.password, args.credentials)
    except (ValueError, SQLAlchemyError) as error:
        print(f"Import failed: {error}", file=sys.stderr)
        return 1

    print("Dataset import completed.")
    for name, count in counts.items():
        print(f"{name.replace('_', ' ')}: {count}")
    print("Existing student account passwords were preserved.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
