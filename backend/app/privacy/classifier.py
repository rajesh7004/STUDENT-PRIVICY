"""Privacy category definitions for university data columns."""

DIRECT_IDENTIFIERS = {"name", "usn", "email", "phone"}
QUASI_IDENTIFIERS = {"age", "gender", "pincode", "department", "semester"}
SENSITIVE_ATTRIBUTES = {"cgpa", "marks", "package", "package_lpa"}


def classify(column: str) -> str:
    """Classify a column name for downstream privacy transformations."""
    name = column.strip().lower()
    if name in DIRECT_IDENTIFIERS:
        return "direct"
    if name in QUASI_IDENTIFIERS:
        return "quasi"
    if name in SENSITIVE_ATTRIBUTES:
        return "sensitive"
    return "other"
