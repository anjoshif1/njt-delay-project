"""What risk scores are matched on and the cut-offs for low, medium and high.

Kept apart from risk_model.py so the live check can use them without the modelling libraries.
"""

import numpy as np
import pandas as pd

# A score is matched on the same place and hour. Also the benchmark every later model must beat:
# the past average for these four
BENCHMARK = ["station", "day_type", "hour", "direction"]

# Risk levels, by predicted % of stops late
MEDIUM_FROM = 15
HIGH_FROM = 30


def risk_level(pct_late):
    """Turn predicted % late into low, medium or high."""
    return pd.cut(pct_late, [-np.inf, MEDIUM_FROM, HIGH_FROM, np.inf], right=False,
                  labels=["low", "medium", "high"])
