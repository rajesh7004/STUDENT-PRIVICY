"""Password hashing and short lived JWT helpers."""

from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext

from .config import settings

password_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """Hash a password using bcrypt before it reaches the database."""
    return password_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Check a supplied password against its stored bcrypt hash."""
    try:
        return password_context.verify(password, password_hash)
    except (ValueError, TypeError):
        return False


def create_access_token(user_id: int) -> str:
    """Create a signed token whose lifetime is controlled by configuration."""
    expiry = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_minutes)
    return jwt.encode({"sub": str(user_id), "exp": expiry}, settings.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> int:
    """Return the token subject, raising JWTError for invalid claims."""
    payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    return int(payload["sub"])
