"""Username and temporary password conventions."""
import secrets
import string

STUDENT_PREFIX = ""
STAFF_PREFIX = "staff"
SUFFIX_LENGTH = 4

def student_username(department: str, usn: str) -> str:
    return f"{department.lower()}.{usn.lower()}"

def staff_username(db, department: str) -> str:
    prefix = f"{department.lower()}.{STAFF_PREFIX}"
    existing = {row[0] for row in db.query(__import__('app.models', fromlist=['User']).User.username).filter(
        __import__('app.models', fromlist=['User']).User.username.like(f"{prefix}%")).all()}
    number = 1
    while f"{prefix}{number:02d}" in existing:
        number += 1
    return f"{prefix}{number:02d}"

def temporary_password(base: str) -> str:
    alphabet = string.ascii_letters + string.digits
    return f"{base.upper()}@{''.join(secrets.choice(alphabet) for _ in range(SUFFIX_LENGTH))}"
