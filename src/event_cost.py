"""Extra cost of delay on MetLife game days for the shared-track lines (Part 2).

Reuse in code:
    from event_cost import riders_per_stop, game_costs, per_game_summary, season_total

For each game: regular riders on trains in a window x extra delay in that window (game day
minus matched normal days, from event_effect.py). Fans are not counted.
"""

import numpy as np
import pandas as pd
from scipy import stats

from cost_model import GROUP, prepare_stops, rider_minutes, station_riders
from event_effect import window_labels
from event_model import GAME_WINDOWS, SHUTTLE_LINES
from settings import VALUE_OF_TIME, VALUE_OF_TIME_WAITING

SATURDAY, SUNDAY = 5, 6

# Average boardings per (Saturday, Sunday), FY2018. No FY2019 weekend table was found.
# Source: NJ TRANSIT, "FY2018 - NJT Rail Average Weekend boarding by Station", obtained by
# Myles Zhang through a records request and posted at
# https://myleszhang.org/2019/03/08/new-jersey-transit-ridership/
WEEKEND_BOARDINGS = {
    "Rutherford": (212, 163), "Wesmont": (50, 38), "Garfield": (38, 29), "Plauderville": (124, 95),
    "Broadway Fair Lawn": (63, 49), "Radburn Fair Lawn": (256, 197), "Glen Rock": (215, 165),
    "Kingsland": (109, 84), "Lyndhurst": (133, 102), "Delawanna": (120, 92), "Passaic": (119, 91),
    "Clifton": (168, 129), "Paterson": (221, 170), "Hawthorne": (137, 105), "Ridgewood": (475, 365),
    "Ho-Ho-Kus": (106, 82), "Waldwick": (110, 84), "Allendale": (101, 77), "Ramsey Main St": (148, 113),
    "Ramsey Route 17": (201, 154), "Mahwah": (46, 35), "Suffern": (168, 129), "Wood Ridge": (43, 35),
    "Teterboro": (0, 0), "Essex Street": (55, 45), "Anderson Street": (67, 55),
    "New Bridge Landing": (74, 61), "River Edge": (63, 52), "Oradell": (57, 46), "Emerson": (30, 24),
    "Westwood": (71, 58), "Hillsdale": (62, 51), "Woodcliff Lake": (0, 0), "Park Ridge": (31, 25),
    "Montvale": (28, 23),
}


def riders_per_stop(tagged, boardings):
    """Average regular riders on each scheduled stop of the shared-track lines.

    Adding up `riders` over a set of clock hours gives riders on an average day of that
    type. Weekday riders follow notebook 07. Weekend riders are split evenly over the
    trains at their station, because the hourly counts exist only for weekdays.
    """
    weekday_riders, place = station_riders(boardings)
    weekend = pd.DataFrame(WEEKEND_BOARDINGS, index=["saturday", "sunday"]).T
    plans = [("weekday", (0, 1, 2, 3, 4), weekday_riders, {}),
             ("saturday", (SATURDAY,), weekend["saturday"], {"hours": "even", "printed_trips": False}),
             ("sunday", (SUNDAY,), weekend["sunday"], {"hours": "even", "printed_trips": False})]
    out = []
    for name, days, riders, options in plans:
        stops = prepare_stops(tagged, place, days)
        if name != "weekday":
            stops = stops[stops["line"].isin(SHUTTLE_LINES)]
        table = rider_minutes(stops, riders, **options)
        table["riders"] = table["riders"] / table["trains"]
        stops = stops.merge(table[GROUP + ["line", "riders"]], on=GROUP + ["line"])
        stops["since_midnight"] = (stops["scheduled_time"] - stops["date"]).dt.total_seconds() / 60
        out.append(stops.loc[stops["line"].isin(SHUTTLE_LINES), ["line", "since_midnight", "riders"]]
                   .assign(service=name))
    return pd.concat(out, ignore_index=True)


def game_costs(per_game, kickoffs, riders):
    """One row per game, shared-track line and window: riders, extra delay, rider-hours, dollars.

    per_game   output of event_effect.compare_games
    kickoffs   Series of kickoff times (HH:MM) by date
    A line and window without enough data gets the average of games of the same type.
    """
    games = per_game[per_game["line"].isin(SHUTTLE_LINES) & per_game["window"].isin(GAME_WINDOWS)].copy()
    games["filled"] = ~games["enough_data"]
    games["extra_delay"] = games["extra_delay"].where(games["enough_data"])
    games["extra_delay"] = games["extra_delay"].fillna(
        games.groupby(["day_type", "line", "window"])["extra_delay"].transform("mean"))

    services = {date: {SATURDAY: "saturday", SUNDAY: "sunday"}.get(date.day_of_week, "weekday")
                for date in games["date"].unique()}
    counts = []
    for date, service in services.items():
        kickoff = pd.Timedelta(kickoffs[date] + ":00").total_seconds() / 60
        day = riders[riders["service"] == service]
        window = window_labels(day["since_midnight"] - kickoff)
        counts.append(day.groupby(["line", window.rename("window")])["riders"].sum().rename("riders")
                      .reset_index().assign(date=date))
    games = games.merge(pd.concat(counts), on=["date", "line", "window"], how="left").fillna({"riders": 0})
    games["rider_hours"] = games["riders"] * games["extra_delay"] / 60
    return games[["date", "day_type", "line", "window", "riders", "extra_delay", "filled", "rider_hours"]]


def per_game_summary(costs):
    """Average extra cost per game by day type, with a 95% interval across games."""
    totals = costs.groupby(["day_type", "date"])[["riders", "rider_hours"]].sum()
    grouped = totals.groupby("day_type")
    out = grouped.mean().join(grouped["rider_hours"].agg(median_hours="median", games="size", error="sem"))
    margin = stats.t.ppf(0.975, out["games"] - 1) * out["error"]
    out["hours_low"], out["hours_high"] = out["rider_hours"] - margin, out["rider_hours"] + margin
    out["dollars"] = out["rider_hours"] * VALUE_OF_TIME
    out["dollars_low"], out["dollars_high"] = out["hours_low"] * VALUE_OF_TIME, out["hours_high"] * VALUE_OF_TIME
    out["dollars_waiting"] = out["rider_hours"] * VALUE_OF_TIME_WAITING
    return out


def season_total(summary, seasons=2):
    """Extra rider-hours per season for both teams' home games, with a 95% interval."""
    games = summary["games"] / seasons
    hours = (games * summary["rider_hours"]).sum()
    margin = 1.96 * np.sqrt(((games * summary["error"]) ** 2).sum())
    return pd.Series({"games": games.sum(), "rider_hours": hours, "hours_low": hours - margin,
                      "hours_high": hours + margin})
