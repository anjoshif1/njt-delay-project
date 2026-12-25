"""Combine and clean the monthly NJ Transit rail CSVs.

Run from the command line:
    python src/clean.py

Or reuse in code:
    from clean import load_clean_data
    df = load_clean_data()
"""

from pathlib import Path

import pandas as pd

from settings import PROCESSED_DIR, RAW_DIR

# Monthly train files, e.g. 2018_08.csv (data-raw also holds other CSVs)
RAW_PATTERN = "[0-9][0-9][0-9][0-9]_[0-9][0-9].csv"

# Raw name (surrounding spaces removed) -> standard name
LINE_NAMES = {
    "Atl. City Line": "Atlantic City Line",
    "Bergen Co. Line": "Bergen County Line",
    "Gladstone Branch": "Gladstone Branch",
    "Main Line": "Main Line",
    "Meadowlands Rail": "Meadowlands Rail",
    "Montclair-Boonton": "Montclair-Boonton Line",
    "Morristown Line": "Morristown Line",
    "No Jersey Coast": "North Jersey Coast Line",
    "Northeast Corrdr": "Northeast Corridor",
    "Pascack Valley": "Pascack Valley Line",
    "Princeton Shuttle": "Princeton Shuttle",
    "Raritan Valley": "Raritan Valley Line",
}

# Standard names of lines to leave out: both have gaps in the 2018 data
DROP_LINES = ["Atlantic City Line", "Princeton Shuttle"]

# A recorded time is suspect if the train then reaches the next stop in less than
# this share of the scheduled time. For example, some trains are recorded leaving
# Trenton and passing Hamilton, 6 scheduled minutes away, 1 minute apart.
MIN_RUN_SHARE = 0.5


def flag_suspect_time(df, usable):
    """Return True for usable stops whose recorded time is probably wrong.

    Compares the time to the train's next stop with the schedule. The next stop
    must be usable too, because estimated times cannot be trusted for this.
    """
    stops = df.loc[df["stop_sequence"].notna(), ["date", "train_id", "stop_sequence",
                                                 "scheduled_time", "actual_time"]]
    stops = stops.assign(usable=usable).sort_values(["date", "train_id", "stop_sequence"])
    after = stops.groupby(["date", "train_id"])[["scheduled_time", "actual_time", "usable"]].shift(-1)
    scheduled_run = after["scheduled_time"] - stops["scheduled_time"]
    actual_run = after["actual_time"] - stops["actual_time"]
    suspect = stops["usable"] & after["usable"].eq(True) & (actual_run < MIN_RUN_SHARE * scheduled_run)
    return suspect.reindex(df.index, fill_value=False)


def load_clean_data(raw_dir=RAW_DIR, verbose=True):
    """Load every monthly CSV in raw_dir and return one cleaned DataFrame.

    Keeps NJ Transit rows only, standardizes `line` (the original is kept in
    `line_raw`), drops the lines in DROP_LINES, parses date/time columns, and
    adds `is_cancelled`, `is_estimated`, `suspect_time` and `use_for_delay`. No
    rows are dropped for missing or unusual values.

    `use_for_delay` is True only for rows that are not cancelled, not
    estimated, have a delay value, and do not have a suspect time.
    """
    paths = sorted(Path(raw_dir).glob(RAW_PATTERN))
    if not paths:
        raise FileNotFoundError(f"No monthly CSV files (YYYY_MM.csv) found in {raw_dir}")

    frames = []
    for path in paths:
        raw = pd.read_csv(path, dtype={"train_id": str})
        njt = raw[raw["type"] == "NJ Transit"]
        if verbose:
            print(f"{path.name}: kept {len(njt):,} of {len(raw):,} rows")
        frames.append(njt)
    df = pd.concat(frames, ignore_index=True)

    # Stop on an unknown name instead of silently leaving it blank.
    df = df.rename(columns={"line": "line_raw"})
    stripped = df["line_raw"].str.strip()
    unknown = sorted(stripped[~stripped.isin(LINE_NAMES)].astype(str).unique())
    if unknown:
        raise ValueError(f"Line names missing from LINE_NAMES: {unknown}")
    df["line"] = stripped.map(LINE_NAMES)

    dropped = df["line"].isin(DROP_LINES)
    if verbose:
        print("\nDropped lines:")
        for name, count in df.loc[dropped, "line"].value_counts().items():
            print(f"  {name}: {count:,} rows")
    df = df[~dropped].reset_index(drop=True)

    if verbose:
        print("\nLine name mapping (quotes show stray spaces):")
        mapping = df[["line_raw", "line"]].drop_duplicates().sort_values("line")
        for raw_name, name in mapping.itertuples(index=False):
            print(f"  {raw_name!r:22} -> {name!r}")

    # An unexpected format raises an error rather than becoming blank.
    df["date"] = pd.to_datetime(df["date"], format="%Y-%m-%d")
    for col in ["scheduled_time", "actual_time"]:
        df[col] = pd.to_datetime(df[col], format="%Y-%m-%d %H:%M:%S")

    df["is_cancelled"] = df["status"] == "cancelled"
    df["is_estimated"] = df["status"] == "estimated"
    usable = ~df["is_cancelled"] & ~df["is_estimated"] & df["delay_minutes"].notna()
    df["suspect_time"] = flag_suspect_time(df, usable)
    df["use_for_delay"] = usable & ~df["suspect_time"]
    if verbose:
        print(f"\nSuspect times: {df['suspect_time'].sum():,} of {usable.sum():,} otherwise usable rows")
        print(f"Usable for delay: {df['use_for_delay'].sum():,}")
    return df


def main(raw_dir=RAW_DIR, out_dir=PROCESSED_DIR):
    df = load_clean_data(raw_dir)
    out_path = Path(out_dir) / "clean.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False)
    print(f"\nSaved {len(df):,} rows to {out_path}")


if __name__ == "__main__":
    main()
