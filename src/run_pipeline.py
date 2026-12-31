"""Run the whole data pipeline: clean, events, weather, tagging, risk scores.

    python src/run_pipeline.py
    python src/run_pipeline.py --raw-dir other-data --out-dir other-output --train-before 2025-11-01

The defaults come from src/settings.py. The input folder is only read, never changed.
It must contain:
    YYYY_MM.csv                    monthly train data, same columns as the Kaggle files
    giants_YYYY_schedule.csv,      NFL schedules
    jets_YYYY_schedule.csv
    weather_newark_*.csv           NOAA daily weather covering every train date

For a new season, also update by hand: KICKOFFS and LOOKED_UP_GAMES in build_events.py,
EXCLUDE_FROM_COMPARISON in tag_events.py, and HOLIDAYS and PARTIAL_DATA_DAYS in settings.py
(the tagging step lists days with too few trains).

Not included: boardings.csv (src/build_boardings.py), which was typed in from a scan,
and the outputs of the notebooks.
"""

import argparse
import time
from pathlib import Path

import build_events
import clean
import risk_model
import tag_events
import weather
from settings import HOLDOUT_START, PROCESSED_DIR, RAW_DIR


def warn_about_holidays(raw_dir):
    """The holiday list is typed in by year, so a new year needs new dates."""
    years = {p.name[:4] for p in Path(raw_dir).glob(clean.RAW_PATTERN)}
    missing = sorted(years - {day[:4] for day in tag_events.HOLIDAYS})
    if missing:
        print(f"WARNING: no holidays listed for {', '.join(missing)}. Update HOLIDAYS in settings.py.")


def run(raw_dir=RAW_DIR, out_dir=PROCESSED_DIR, train_before=HOLDOUT_START):
    raw_dir, out_dir = Path(raw_dir).resolve(), Path(out_dir).resolve()
    if out_dir == raw_dir:
        raise ValueError("The output folder must not be the input folder")
    warn_about_holidays(raw_dir)

    steps = [
        ("Clean the train data", lambda: clean.main(raw_dir, out_dir)),
        ("Build the event list", lambda: build_events.main(raw_dir, out_dir)),
        ("Check the weather", lambda: weather.main(raw_dir)),
        ("Tag events and weather", lambda: tag_events.main(raw_dir, out_dir)),
        ("Score the risk", lambda: risk_model.main(out_dir, train_before)),
    ]
    for number, (name, step) in enumerate(steps, 1):
        print(f"\n=== Step {number} of {len(steps)}: {name} ===")
        start = time.time()
        step()
        print(f"({time.time() - start:.0f} seconds)")


def main():
    parser = argparse.ArgumentParser(description="Run the NJ TRANSIT delay pipeline.")
    parser.add_argument("--raw-dir", default=RAW_DIR, help="input data folder")
    parser.add_argument("--out-dir", default=PROCESSED_DIR, help="folder for the results")
    parser.add_argument("--train-before", default=HOLDOUT_START, help="train on dates before this (YYYY-MM-DD)")
    args = parser.parse_args()
    run(args.raw_dir, args.out_dir, args.train_before)


if __name__ == "__main__":
    main()
