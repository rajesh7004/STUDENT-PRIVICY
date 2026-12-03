"""Re-identification risk estimates for quasi-identifier equivalence classes."""

import pandas as pd


def reidentification_risk(frame: pd.DataFrame, quasi: list[str], k: int) -> float:
    """Return the fraction of rows in groups smaller than the requested k."""
    present = [column for column in quasi if column in frame]
    if frame.empty or not present:
        return 0.0
    group_sizes = frame.groupby(present, dropna=False)[present[0]].transform("size")
    return float((group_sizes < k).mean())
