"""Shared authenticated user and role dependencies."""

from collections.abc import Callable

from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy.orm import Session

from .database import get_db
from .models import User
from .security import decode_access_token

oauth_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def get_current_user(token: str = Depends(oauth_scheme), db: Session = Depends(get_db)) -> User:
    """Resolve an active user from a valid bearer token."""
    try:
        user_id = decode_access_token(token)
    except (JWTError, KeyError, ValueError) as error:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from error
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Inactive user")
    return user


def require_roles(*roles: str) -> Callable:
    """Build a dependency that permits only the listed account roles."""
    def check_role(user: User = Depends(get_current_user)) -> User:
        """Reject callers whose role is outside the route policy."""
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Insufficient role")
        return user
    return check_role
