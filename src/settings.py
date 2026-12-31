"""Project-wide settings: folders, the training cutoff, holidays and the cost of delay.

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

# Weekdays when NJ TRANSIT runs a holiday or weekend train schedule. Add new years here.
HOLIDAYS = [
    # 2018-2019: only the days in the data with clearly fewer trains. Columbus Day, Veterans Day
    # and the day after Thanksgiving had about as many trains as a normal weekday.
    "2018-09-03",  # Labor Day
    "2018-11-22",  # Thanksgiving
    "2018-12-25",  # Christmas Day
    "2019-09-02",  # Labor Day
    "2019-11-28",  # Thanksgiving
    "2019-12-25",  # Christmas Day
    # The live history starts on December 31, 2026. From then on: every holiday on NJ TRANSIT's list, https://www.njtransit.com/holidayservice
    # (read December 30, 2026). The two observed dates are expected, not yet announced.
    "2026-12-25",  # Christmas Day
    "2027-01-01",  # New Year's Day
    "2027-01-18",  # Martin Luther King Jr. Day
    "2027-02-15",  # Presidents' Day
    "2027-03-26",  # Good Friday
    "2027-05-31",  # Memorial Day
    "2027-07-05",  # Independence Day, observed (July 4 is a Sunday)
    "2027-09-06",  # Labor Day
    "2027-10-11",  # Columbus Day
    "2027-11-11",  # Veterans Day
    "2027-11-25",  # Thanksgiving
    "2027-11-26",  # Day after Thanksgiving
    "2027-12-24",  # Christmas Day, observed (December 25 is a Saturday)
]

# Days when the public feed recorded only part of the trains. They are left out of tagged.csv,
# so out of every result. Found by comparing each day's train count with the median for the same
# month and kind of day (weekday, Saturday, Sunday): these are the days under 80%, apart from the
# HOLIDAYS above, which ran a complete holiday timetable. low_coverage_days in tag_events.py
# repeats the check.
PARTIAL_DATA_DAYS = [
    "2018-10-31",  # 418 trains, 66% of normal: most trains before 10 am are missing
    "2018-12-26",  # 409 trains, 66%. From here to December 31 some lines are nearly complete
    "2018-12-27",  # 276 trains, 45%    and others almost empty, at all hours
    "2018-12-28",  # 285 trains, 46%
    "2018-12-29",  # 123 trains, 40%
    "2018-12-30",  # 126 trains, 42%. Also a game day (Cowboys at Giants)
    "2018-12-31",  # 300 trains, 49%
]
MIN_DAY_COVERAGE = 0.8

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
