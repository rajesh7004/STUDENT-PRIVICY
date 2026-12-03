"""K-anonymity transformation with progressive quasi-identifier coarsening."""

import pandas as pd

from .generalization import generalize_frame
from .masking import mask_frame
from .risk import reidentification_risk

QUASI_COLUMNS = ("age", "gender", "pincode", "department", "semester")
COARSEN_ORDER = ("pincode", "age", "semester", "gender", "department")


def anonymize(frame: pd.DataFrame, k: int) -> tuple[pd.DataFrame, dict]:
    """Generalize quasi-identifiers and suppress rows until every class meets k."""
    if k < 2:
        raise ValueError("k must be at least 2")
    protected = generalize_frame(mask_frame(frame))
    quasi = [column for column in QUASI_COLUMNS if column in protected]
    risk_before = reidentification_risk(protected, quasi, k)
    active = list(quasi)
    for column in COARSEN_ORDER:
        if classes_are_safe(protected, active, k):
            break
        if column in protected:
            protected[column] = "*"
            active.remove(column)
    if not active:
        active = ["department"] if "department" in protected else []
    output = suppress_unsafe(protected, active, k)
    risk_after = reidentification_risk(output, active, k)
    report = {"before_risk": risk_before, "after_risk": risk_after,
              "suppressed": len(protected) - len(output), "k": k}
    return output, report


def classes_are_safe(frame: pd.DataFrame, columns: list[str], k: int) -> bool:
    """Check whether all current quasi-identifier groups satisfy the k floor."""
    if len(frame) < k:
        return False
    if not columns:
        return True
    sizes = frame.groupby(columns, dropna=False)[columns[0]].transform("size")
    return bool((sizes >= k).all())


def suppress_unsafe(frame: pd.DataFrame, columns: list[str], k: int) -> pd.DataFrame:
    """Remove undersized equivalence classes after available coarsening."""
    if len(frame) < k:
        return frame.iloc[:0].copy()
    if not columns:
        return frame.copy()
    sizes = frame.groupby(columns, dropna=False)[columns[0]].transform("size")
    return frame.loc[sizes >= k].copy()
