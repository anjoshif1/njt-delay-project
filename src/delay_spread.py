"""Follow each train stop by stop: where delays start and how they grow (Part 1).

Reuse in code:
    from delay_spread import follow_trains, station_order, spread_table, train_summary
"""

from collections import Counter
from graphlib import TopologicalSorter

import numpy as np
import pandas as pd

from baseline import LATE_MINUTES

OUTBOUND, INBOUND = "outbound", "inbound"
KEYS = ["line", "direction"]


def follow_trains(df):
    """Return the scheduled stops in travel order, with columns that compare each
    stop with the one before it on the same train. Only use_for_delay stops count
    as measured.

    direction     odd train numbers run outbound (away from New York, Hoboken or
                  Newark) and even numbers run inbound
    follows       the previous stop of the trip is present and usable, so the
                  change in delay can be measured
    added_delay   delay here minus delay at the previous stop (blank if not follows)
    is_late       usable and LATE_MINUTES or more behind schedule
    first_late    the first late stop of the trip
    located       for first_late rows: the stop before was measured (or this is the
                  start of the trip), so the delay really started here
    """
    df = df[df["stop_sequence"].notna()].sort_values(
        ["date", "train_id", "stop_sequence"], ignore_index=True)
    number = pd.to_numeric(df["train_id"])
    df["direction"] = np.where(number % 2 == 1, OUTBOUND, INBOUND)

    train = [df["date"], df["train_id"]]
    grouped = df.groupby(["date", "train_id"])
    previous_station = grouped["to"].shift()

    previous_usable = grouped["use_for_delay"].shift().eq(True)

    df["trip_start"] = previous_station.isna() & (df["from"] == df["to"])
    df["follows"] = df["use_for_delay"] & previous_usable & (df["from"] == previous_station)
    df["added_delay"] = (df["delay_minutes"] - grouped["delay_minutes"].shift()).where(df["follows"])

    df["is_late"] = df["use_for_delay"] & (df["delay_minutes"] >= LATE_MINUTES)
    late_so_far = df["is_late"].astype(int).groupby(train).cumsum()
    df["first_late"] = df["is_late"] & (late_so_far == 1)
    df["already_late"] = (late_so_far - df["is_late"].astype(int)) > 0
    df["located"] = df["first_late"] & (df["trip_start"] | df["follows"])
    return df


def station_order(stops, min_share=0.002):
    """Return {(line, direction): [stations in travel order]}.

    Built from which station follows which on real trips. Links used by very few
    trains (below min_share of the line's trains) are ignored as odd routings.
    """
    orders = {}
    for key, group in stops.groupby(KEYS):
        trains = group.groupby(["date", "train_id"]).ngroups
        previous = group.groupby(["date", "train_id"])["to"].shift()
        links = Counter(zip(previous[previous.notna()], group.loc[previous.notna(), "to"]))
        sorter = TopologicalSorter()
        for (a, b), count in links.items():
            if count >= min_share * trains:
                sorter.add(b, a)
        orders[key] = list(sorter.static_order())
    return orders


def spread_table(stops, orders):
    """One row per line, direction and station, in travel order.

    stops           measured stops, not counting trains that start here
    avg_delay       their average delay
    added_delay     average minutes gained since the previous stop, same train
    first_late      late trains whose delay started here (located only)
    share_of_starts first_late as % of all located starts on that line and direction
    chance          % of on-time-so-far trains that become late here
    """
    measured = stops[stops["use_for_delay"]]
    by = KEYS + ["to"]
    moving = measured[~measured["trip_start"]].groupby(by)["delay_minutes"].agg(stops="size", avg_delay="mean")
    table = moving.join(measured.groupby(by)["added_delay"].mean(), how="outer")
    table["first_late"] = stops[stops["located"]].groupby(by).size()
    at_risk = measured[(measured["trip_start"] | measured["follows"]) & ~measured["already_late"]].groupby(by).size()
    table["first_late"] = table["first_late"].fillna(0)
    table["share_of_starts"] = (
        table["first_late"] / table.groupby(level=KEYS)["first_late"].transform("sum") * 100)
    table["chance"] = table["first_late"] / at_risk * 100

    index = pd.MultiIndex.from_tuples(
        [(*key, station) for key, stations in orders.items() for station in stations], names=by)
    table = table.reindex(index).reset_index().rename(columns={"to": "station"})
    counts = ["stops", "first_late"]
    table[counts] = table[counts].fillna(0).astype(int)
    table.insert(2, "position", table.groupby(KEYS).cumcount() + 1)
    return table


def train_summary(stops, by=KEYS):
    """Per line and direction: how many trains become late and what happens next.

    pct_late_ever       % of measured trains that are late at any measured stop
    pct_start_late      % of late trains already late leaving their first stop
    pct_located         % of late trains whose starting point is known
    pct_recover         % of late trains no longer late at their last measured stop
    """
    measured = stops[stops["use_for_delay"]]
    trains = measured.groupby(list(by) + ["date", "train_id"]).agg(
        late=("is_late", "any"), last_late=("is_late", "last"),
        located=("located", "any")).reset_index()
    start = measured[measured["first_late"] & measured["trip_start"]].groupby(list(by)).size()
    late = trains[trains["late"]].groupby(list(by))
    out = trains.groupby(list(by)).agg(trains=("late", "size"), late_trains=("late", "sum"))
    out["pct_late_ever"] = out["late_trains"] / out["trains"] * 100
    out["pct_start_late"] = start / out["late_trains"] * 100
    out["pct_located"] = late["located"].mean() * 100
    out["pct_recover"] = (1 - late["last_late"].mean()) * 100
    return out
