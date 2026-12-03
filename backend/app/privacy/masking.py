"""Direct identifier removal and salted hashing helpers."""

import hashlib
from typing import Any

import pandas as pd

from .classifier import DIRECT_IDENTIFIERS


def mask_value(value: Any, salt: str) -> str | None:
    """Return a salted SHA-256 digest when a consumer needs a stable token."""
    if value is None or pd.isna(value):
        return None
    return hashlib.sha256(f"{salt}{value}".encode("utf-8")).hexdigest()


def mask_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Drop direct and internal row identifiers before data leaves admin scope."""
    hidden = DIRECT_IDENTIFIERS | {"id", "student_id"}
    return frame.drop(columns=[column for column in hidden if column in frame], errors="ignore").copy()
