"""Project-wide settings: folders, the training cutoff and the cost of delay.

Source for the value of time: USDOT, Benefit-Cost Analysis Guidance for
Discretionary Grant Programs (December 2025), Appendix A, Table A-2, in 2024
dollars per person-hour. That table lists:
    personal travel                    20.10
    business travel                    34.60
    all purposes                       21.80
    walking, waiting and transfer      40.20
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Input data folder. To use another one without editing this file:
#     python src/run_pipeline.py --raw-dir some/folder
RAW_DIR = ROOT / "data-raw"
PROCESSED_DIR = ROOT / "data-processed"

# Models train on dates before this and are tested from it on
HOLDOUT_START = "2019-11-01"

# 261 weekdays in 2019 minus the six major holidays
WEEKDAYS_PER_YEAR = 255

# Base case: personal travel, the rate USDOT says to use for commuting
VALUE_OF_TIME = 20.10

# High case, for time spent waiting on a platform
VALUE_OF_TIME_WAITING = 40.20

# Yearly weekday cost of delay to quote, in millions of dollars (notebook 07). It is set a
# little below the line table's total because most alternative assumptions lower it.
COST_QUOTED = 130
COST_QUOTED_RANGE = (90, 140)
