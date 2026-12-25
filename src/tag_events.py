"""Tag every cleaned row with MetLife game-day information and daily weather.

Run from the command line (after clean.py and build_events.py):
    python src/tag_events.py

Or reuse in code:
    from tag_events import tag_events
    tagged = tag_events(clean_df, events_df)

Columns added:
    is_event_day          True if there is an NFL home game at MetLife that day
    kickoff_time          scheduled kickoff (Eastern); blank on other days
    minutes_from_kickoff  scheduled stop time minus kickoff, in minutes
                          (negative = before kickoff); blank on other days
    event_window          pre_event / during / post_event / outside on game days,
                          no_event on other days, blank if a game-day row has no
                          scheduled time
    is_comparison_day     True if the day can stand in for a normal day
tagged.csv also gets the weather columns described in weather.py.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from settings import PROCESSED_DIR, RAW_DIR
from weather import add_weather, load_weather

# Window edges, in minutes from kickoff
PRE_START = -180   # 3 hours before kickoff
POST_START = 150   # 2.5 hours after kickoff
POST_END = 300     # 5 hours after kickoff

# Holidays with a reduced train schedule
HOLIDAYS = [
    "2018-09-03",  # Labor Day
    "2018-11-22",  # Thanksgiving
    "2018-12-25",  # Christmas Day
    "2019-09-02",  # Labor Day
    "2019-11-28",  # Thanksgiving
    "2019-12-25",  # Christmas Day
]

# Days without an NFL game that still should not count as normal days
EXCLUDE_FROM_COMPARISON = [
    "2019-08-01",  # Rolling Stones concert at MetLife
    "2019-08-05",  # Rolling Stones concert at MetLife
    "2019-11-16",  # Meadowlands trains ran without an NFL game
] + HOLIDAYS


# Game days when something other than the game also caused delays. They stay in the data;
# results that depend on them should also be shown without them.
MIXED_CAUSE_DAYS = {
    "2019-11-04": "First day of a new timetable that restored off-peak one-seat Raritan Valley Line "
                  "service, with high delays across the network that evening",
}


def assign_window(minutes):
    """Turn minutes from kickoff into a window name (blank if minutes is blank).

    A stop exactly at kickoff is `during`; stops exactly 2.5 or 5 hours after
    kickoff are `post_event`.
    """
    names = np.select(
        [
            minutes.between(PRE_START, 0, inclusive="left"),
            minutes.between(0, POST_START, inclusive="left"),
            minutes.between(POST_START, POST_END),
        ],
        ["pre_event", "during", "post_event"],
        default="outside",
    )
    return pd.Series(names, index=minutes.index, dtype=object).where(minutes.notna())


def tag_events(df, events, exclude=EXCLUDE_FROM_COMPARISON):
    """Return a copy of df with the event columns added. No rows are dropped.

    `date` is the service day, so a train that runs after midnight still
    belongs to the game the evening before. Scheduled (not actual) times decide
    the window, so a late train cannot move itself into another window.
    """
    df = df.copy()
    game_days = pd.to_datetime(events["date"])
    if game_days.duplicated().any():
        raise ValueError("events has more than one game on the same date")
    if events["kickoff_et"].isna().any():
        raise ValueError("events has games without a kickoff time")
    kickoffs = pd.Series(
        pd.to_datetime(events["date"].astype(str).str[:10] + " " + events["kickoff_et"]).values,
        index=game_days.values,
    )

    df["is_event_day"] = df["date"].isin(kickoffs.index)
    df["kickoff_time"] = df["date"].map(kickoffs)
    df["minutes_from_kickoff"] = (
        (df["scheduled_time"] - df["kickoff_time"]).dt.total_seconds() / 60
    )
    df["event_window"] = assign_window(df["minutes_from_kickoff"])
    df.loc[~df["is_event_day"], "event_window"] = "no_event"
    df["is_comparison_day"] = ~df["is_event_day"] & ~df["date"].isin(pd.to_datetime(exclude))
    return df


def main(raw_dir=RAW_DIR, out_dir=PROCESSED_DIR):
    out_dir = Path(out_dir)
    df = pd.read_csv(
        out_dir / "clean.csv",
        dtype={"train_id": str},
        parse_dates=["date", "scheduled_time", "actual_time"],
    )
    events = pd.read_csv(out_dir / "events.csv")
    tagged = add_weather(tag_events(df, events), load_weather(raw_dir))

    days = tagged.drop_duplicates("date")
    print(f"Event days: {days['is_event_day'].sum()} (games in events.csv: {len(events)})")
    print(f"Comparison days: {days['is_comparison_day'].sum()}")
    neither = days.loc[~days["is_event_day"] & ~days["is_comparison_day"], "date"]
    print("Neither:", ", ".join(neither.dt.strftime("%Y-%m-%d")))
    print("\nRows by window:")
    print(tagged["event_window"].value_counts(dropna=False).to_string())

    out_path = out_dir / "tagged.csv"
    tagged.to_csv(out_path, index=False)
    print(f"\nSaved {len(tagged):,} rows to {out_path}")


if __name__ == "__main__":
    main()
