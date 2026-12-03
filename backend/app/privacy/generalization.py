"""Generalization rules that reduce quasi-identifier detail."""

from typing import Any

import pandas as pd


def age_band(age: Any) -> str:
    """Map an age to a three-year band, or an unknown marker."""
    try:
        lower = (int(age) // 3) * 3
        return f"{lower}-{lower + 2}"
    except (TypeError, ValueError):
        return "unknown"


def generalize_pincode(value: Any) -> str:
    """Keep only the first three postal code digits."""
    text = str(value) if value else ""
    return f"{text[:3]}**" if text else "unknown"


def cgpa_band(value: Any) -> str:
    """Map CGPA to an integer-width band for protected tables."""
    try:
        lower = int(float(value))
        return f"{lower}.0-{lower + 0.9:.1f}"
    except (TypeError, ValueError):
        return "unknown"


def generalize_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Apply configured generalization rules to columns present in a frame."""
    result = frame.copy()
    transforms = {"age": age_band, "pincode": generalize_pincode, "cgpa": cgpa_band}
    for column, transform in transforms.items():
        if column in result:
            result[column] = result[column].map(transform)
    return result
