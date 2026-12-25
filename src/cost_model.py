"""Estimate weekday rider-hours and dollars lost to delay, by line (Part 1).

Reuse in code:
    from cost_model import prepare_stops, station_riders, rider_minutes, line_cost

We know how many people board at each station on an average weekday, but not which
train they take or where they get off. The assumptions that fill the gap:

1. Round trips. Each boarding outside the terminals is one person who rides in
   toward New York, Newark or Hoboken and later rides home to the same station.
   Terminal boardings are those same people going home, so they are not added again.
2. Hours. Riders spread over the day like NJ TRANSIT riders crossing into and out
   of Manhattan (HUB_BOUND below), by the train's time at the city end of its trip.
3. Trains. Within an hour and direction, riders split evenly across the trains that
   stop at their station.
4. Delay felt. Going home: the delay at the rider's own station. Going in: the delay
   at the train's last measured stop, because arrivals at the terminals are estimated.
5. Line totals. Steps 1 to 4 give the average minutes lost per trip on each line. That is
   multiplied by NJ TRANSIT's printed trips for the line (PRINTED_TRIPS), because our own
   split between lines that share stations is poor. Where one printed total covers two
   lines, our split divides it between them.
"""

import numpy as np
import pandas as pd

from baseline import LATE_MINUTES
from delay_spread import INBOUND, OUTBOUND
from settings import VALUE_OF_TIME, VALUE_OF_TIME_WAITING, WEEKDAYS_PER_YEAR
from tag_events import HOLIDAYS

TERMINALS = ["New York Penn Station", "Newark Penn Station", "Hoboken"]
# Secaucus boardings include people changing trains, who are already counted where
# their trip began
TRANSFER_STATIONS = ["Secaucus Upper Lvl", "Secaucus Lower Lvl", "Secaucus Concourse"]

# NJ TRANSIT rail passengers crossing into and out of Manhattan, by hour from midnight,
# on a fall 2019 weekday: (NEC and North Jersey Coast, Midtown Direct).
# Source: NYMTC, Hub Bound Travel Data Report 2019, Appendix III, Section C, page III-31
HUB_BOUND = {
    INBOUND: (
        [259, 461, 108, 0, 0, 1190, 3301, 11255, 16430, 8946, 3198, 2242,
         1457, 1597, 1029, 1746, 2616, 1945, 2281, 1295, 561, 376, 448, 167],
        [17, 0, 0, 0, 0, 669, 2949, 3782, 9497, 4135, 1228, 1387,
         577, 749, 545, 908, 686, 1456, 1289, 441, 495, 741, 306, 108]),
    OUTBOUND: (
        [546, 316, 0, 0, 120, 263, 820, 1334, 1225, 1278, 395, 1067,
         1185, 1330, 2474, 3125, 6319, 15652, 9424, 4728, 2487, 2067, 1684, 1082],
        [532, 0, 0, 0, 0, 74, 598, 1577, 558, 448, 422, 348,
         626, 910, 617, 1297, 4358, 7032, 7107, 2044, 2303, 1451, 1100, 178]),
}

# NJ TRANSIT's own FY2019 weekday passenger trips by line. They set each line's total.
# Source: page 1 of data-raw/NJT_boarding_data_fy2019_2025.pdf
PRINTED_TRIPS = {
    ("Northeast Corridor",): 122650, ("North Jersey Coast Line",): 22800,
    ("Raritan Valley Line",): 22200, ("Morristown Line", "Gladstone Branch"): 59850,
    ("Montclair-Boonton Line",): 18800, ("Main Line", "Bergen County Line"): 31450,
    ("Pascack Valley Line",): 8550,
}

GROUP = ["place", "direction", "city_hour"]


def hour_shares():
    """Share of each direction's daily riders in each hour, at the city end."""
    shares = {d: np.add(*counts) / np.sum(counts) for d, counts in HUB_BOUND.items()}
    return pd.DataFrame(shares).rename_axis("city_hour")


def station_riders(boardings, column="fy2019_weekday_boardings"):
    """Weekday boardings by station, without terminals and Secaucus.

    Also returns a map from rail station to `place`, because one boardings row
    (Glen Rock) covers two rail stations.
    """
    names = boardings.assign(name=boardings["rail_data_stations"].str.split("; ")).explode("name")
    names = names[~names["name"].isin(TERMINALS + TRANSFER_STATIONS)]
    place = names.set_index("name")["station"]
    riders = boardings[boardings["station"].isin(place)].set_index("station")[column]
    return riders, place


def prepare_stops(df, place, days=(0, 1, 2, 3, 4)):
    """One row per stop where riders could board (inbound) or get off (outbound).

    days          days of the week to keep, Monday = 0; weekdays by default
    delay_felt    minutes of delay the rider ends up with (blank if not measured)
    delay_here    delay at this station (blank if not measured)
    delay_end     like delay_felt, but inbound uses the data's estimated delay at the
                  train's last stop
    """
    df = df[df["stop_sequence"].notna() & df["scheduled_time"].notna() & ~df["is_cancelled"]]
    df = df[df["date"].dt.day_of_week.isin(days) & ~df["date"].isin(pd.to_datetime(HOLIDAYS))]
    df = df.sort_values(["date", "train_id", "stop_sequence"], ignore_index=True)
    df["direction"] = np.where(pd.to_numeric(df["train_id"]) % 2 == 1, OUTBOUND, INBOUND)
    inbound = df["direction"] == INBOUND
    df["delay_here"] = df["delay_minutes"].where(df["use_for_delay"])

    train = df.groupby(["date", "train_id"])
    first, last = train["stop_sequence"].transform("min"), train["stop_sequence"].transform("max")
    df["city_hour"] = train["scheduled_time"].transform("last").where(
        inbound, train["scheduled_time"].transform("first")).dt.hour

    # Inbound: the train's last measured stop, if it is at or after this one
    measured_at = df["stop_sequence"].where(df["use_for_delay"])
    last_measured = measured_at.groupby([df["date"], df["train_id"]]).transform("max")
    final_delay = df.groupby(["date", "train_id"])["delay_here"].transform("last")
    df["delay_felt"] = df["delay_here"].where(
        ~inbound, final_delay.where(last_measured >= df["stop_sequence"]))

    end_delay = df.groupby(["date", "train_id"])["delay_minutes"].transform("last")
    df["delay_end"] = df["delay_here"].where(~inbound, end_delay)

    # Nobody gets off at a train's first stop or boards at its last
    possible = np.where(inbound, df["stop_sequence"] < last, df["stop_sequence"] > first)
    df["place"] = df["to"].map(place)
    return df[possible & df["place"].notna()]


def rider_groups(stops, delay="delay_felt", late_only=False):
    """Trains and average delay for each station, direction, city-end hour and line."""
    minutes = stops[delay]
    if late_only:
        minutes = minutes.where(minutes.isna() | (minutes >= LATE_MINUTES), 0)
    table = stops.assign(minutes=minutes).groupby(GROUP + ["line"]).agg(
        trains=("minutes", "size"), delay=("minutes", "mean")).reset_index()

    # Trains without a measured delay get the average of similar trains
    for by in (["place", "direction"], ["line", "direction"]):
        table["delay"] = table["delay"].fillna(table.groupby(by)["delay"].transform("mean"))
    return table


def rider_minutes(stops, riders, delay="delay_felt", hours="hub bound", late_only=False,
                  printed_trips=True):
    """Average weekday riders and rider-minutes lost by line, station, direction and hour.

    hours       "hub bound" uses hour_shares(); "even" gives every train the same riders
    late_only   count only delays of LATE_MINUTES or more
    printed_trips   scale each line to NJ TRANSIT's printed trips (step 5 above)
    """
    table = rider_groups(stops, delay, late_only)
    if hours == "even":
        weight = table["trains"].astype(float)
    else:
        share = hour_shares().stack().rename("share")
        share.index.names = ["city_hour", "direction"]
        table = table.join(share, on=["city_hour", "direction"])
        weight = table["share"] * table["trains"] / table.groupby(GROUP)["trains"].transform("sum")
    # Hours without a train at a station are shared out over the hours that have one
    weight = weight / weight.groupby([table["place"], table["direction"]]).transform("sum")
    table["riders"] = weight * table["place"].map(riders)
    if printed_trips:
        for lines, trips in PRINTED_TRIPS.items():
            on_line = table["line"].isin(lines)
            table.loc[on_line, "riders"] *= trips / table.loc[on_line, "riders"].sum()
    table["rider_minutes"] = table["riders"] * table["delay"]
    return table


def compare_with_printed(table):
    """Trips by line from the station boardings next to NJ TRANSIT's printed trips.

    table is the output of rider_minutes with printed_trips=False.
    """
    ours = table.groupby("line")["riders"].sum()
    rows = [(" + ".join(lines), ours[list(lines)].sum(), trips) for lines, trips in PRINTED_TRIPS.items()]
    return pd.DataFrame(rows, columns=["line", "station_trips", "printed_trips"]).set_index("line")


def line_cost(table):
    """Weekday trips, rider-hours and dollars per year, by line."""
    out = table.groupby("line")[["riders", "rider_minutes"]].sum()
    out = out.rename(columns={"riders": "weekday_trips"})
    out["minutes_per_trip"] = out["rider_minutes"] / out["weekday_trips"]
    out["rider_hours_per_weekday"] = out.pop("rider_minutes") / 60
    out["rider_hours_per_year"] = out["rider_hours_per_weekday"] * WEEKDAYS_PER_YEAR
    out["dollars_per_year"] = out["rider_hours_per_year"] * VALUE_OF_TIME
    out["dollars_per_year_high"] = out["rider_hours_per_year"] * VALUE_OF_TIME_WAITING
    return out.sort_values("dollars_per_year", ascending=False)
