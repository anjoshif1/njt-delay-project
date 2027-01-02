"""Baseline delay and cancellation summaries (Part 1).

Reuse in code:
    from baseline import add_time_features, delay_summary, cancellation_summary
"""

import pandas as pd

from tag_events import HOLIDAYS

LATE_MINUTES = 6  # late = 6+ minutes; NJ TRANSIT counts up to 5 min 59 s as on time
AM_PEAK = (6, 9)  # first and last hour of the peak: 6:00 to 9:59 am
PM_PEAK = (16, 18)  # 4:00 to 6:59 pm; the live check uses the same hours
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def add_time_features(df):
    """Return a copy of df with hour, weekday, day_type, period, is_late and is_first_stop.

    Hours come from the scheduled time; weekday comes from `date`, the service
    day, so a 12:30 am train counts with the evening before.

    period: `AM peak` is 6:00-9:59 and `PM peak` is 16:00-18:59, on weekdays that
    are not holidays, in both directions. Everything else is `off-peak`.
    """
    df = df.copy()
    df["hour"] = df["scheduled_time"].dt.hour.astype("Int64")
    df["weekday"] = pd.Categorical(df["date"].dt.day_name(), WEEKDAYS, ordered=True)
    weekend = df["date"].dt.day_of_week >= 5
    df["day_type"] = weekend.map({True: "weekend", False: "weekday"})

    workday = ~weekend & ~df["date"].isin(pd.to_datetime(HOLIDAYS))
    df["period"] = "off-peak"
    df.loc[workday & df["hour"].between(*AM_PEAK).fillna(False).astype(bool), "period"] = "AM peak"
    df.loc[workday & df["hour"].between(*PM_PEAK).fillna(False).astype(bool), "period"] = "PM peak"

    df["is_late"] = df["delay_minutes"] >= LATE_MINUTES
    # The first row of a trip is the departure from its starting station.
    df["is_first_stop"] = df["from"] == df["to"]
    return df


def delay_summary(df, by):
    """Usable stops, average and median delay, and % of stops late, by group."""
    usable = df[df["use_for_delay"]]
    out = usable.groupby(by, observed=True).agg(
        stops=("delay_minutes", "size"),
        avg_delay=("delay_minutes", "mean"),
        median_delay=("delay_minutes", "median"),
        pct_late=("is_late", "mean"),
    )
    out["pct_late"] *= 100
    return out


def cancellation_summary(df, by="line"):
    """Cancellations by group, counted by train (unique date + train_id).

    `by` must be constant within a train, such as line or date.
    """
    keys = [by] if isinstance(by, str) else list(by)
    train_keys = list(dict.fromkeys(keys + ["date", "train_id"]))
    trains = df.groupby(train_keys, observed=True)["is_cancelled"].agg(["any", "all"]).reset_index()
    out = trains.groupby(keys, observed=True).agg(
        trains=("any", "size"), fully_cancelled=("all", "sum"), any_cancelled=("any", "sum"))
    out["partly_cancelled"] = out.pop("any_cancelled") - out["fully_cancelled"]
    out["pct_fully"] = out["fully_cancelled"] / out["trains"] * 100
    out["pct_any"] = (out["fully_cancelled"] + out["partly_cancelled"]) / out["trains"] * 100
    return out
