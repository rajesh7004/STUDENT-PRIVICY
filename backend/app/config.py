"""Application configuration loaded from environment variables."""

import os
import secrets
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Settings required to start the development application."""

    def __init__(self) -> None:
        """Load deployment configuration without embedding a secret in source."""
        self.database_url = os.getenv("DATABASE_URL", "sqlite:///./university.db")
        self.secret_key = os.getenv("SECRET_KEY") or secrets.token_urlsafe(32)
        self.access_token_minutes = int(os.getenv("ACCESS_TOKEN_MINUTES", "720"))
        self.frontend_origin = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")


settings = Settings()
