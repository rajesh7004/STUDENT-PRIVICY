"""Authentication endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_current_user
from ..models import User
from ..schemas import LoginRequest
from ..security import create_access_token, verify_password
from ..services.audit_service import record_event

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/login")
def login(body: LoginRequest, db: Session = Depends(get_db)) -> dict:
    """Authenticate credentials and return a bearer token."""
    user = db.query(User).filter_by(username=body.username).first()
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    record_event(db, user, "login")
    return {"access_token": create_access_token(user.id), "token_type": "bearer", "role": user.role}


@router.get("/me")
def read_me(user: User = Depends(get_current_user)) -> dict:
    """Return the authenticated account's non-sensitive role context."""
    return {"id": user.id, "username": user.username, "role": user.role,
            "department": user.department, "student_id": user.student_id}
