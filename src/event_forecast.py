"""Dashboard forecast: % of stops late in each game window, for a typical game (Part 2).

Method: the benchmark plus the combined event feature (event_model.py). It describes an
average game. The range shows how far past games landed from their forecast.

Reuse in code:
    from event_forecast import typical_game_forecast
"""

import pandas as pd

from event_model import (GAME_WINDOWS, fit_benchmark_plus_events, hold_out_each_game,
                         predict_benchmark_plus_events)
from risk_model import past_average

LABEL = "expected for a typical game"
LOW, HIGH = 0.1, 0.9   # the range covers 8 in 10 past games
MIN_GAMES = 5          # past games needed to show a line or station
MIN_STOPS = 3          # stops needed on one night to count it in the range
ALL_STATIONS = "All stations"

KEYS = ["line", "station", "game", "window"]
TYPE = ["game", "window", "shares_track", "level"]


def _with_line_totals(stops):
    """Add game and window names, and repeat the stops as an all-stations group."""
    stops = stops.assign(game=stops["weeknight_game"].map({True: "weeknight", False: "weekend"}),
                         window=stops["event_window"], level="station")
    return pd.concat([stops, stops.assign(station=ALL_STATIONS, level="line")])


def typical_game_forecast(rows, held_out=None):
    """One row per line, station, game type and window, plus one per line for all stations.

    expected_pct_late     for the trains usually scheduled in that window
    normal_pct_late       the same trains on a day without a game (the past average)
    low, high             range for one game: held-out forecast errors of past games of the
                          same type, taken at the same level (one line or one station)
    rows is the output of add_event_features, using every date available.
    """
    in_games = rows[rows["event_window"].isin(GAME_WINDOWS)]
    fitted = fit_benchmark_plus_events(rows)
    in_games = in_games.assign(expected=predict_benchmark_plus_events(fitted, in_games),
                               normal=past_average(fitted[0], in_games))
    out = _with_line_totals(in_games).groupby(KEYS + ["shares_track", "level"]).agg(
        expected_pct_late=("expected", "mean"), normal_pct_late=("normal", "mean"),
        past_games=("date", "nunique"), past_stops=("date", "size"))
    out[["expected_pct_late", "normal_pct_late"]] *= 100
    out = out[out["past_games"] >= MIN_GAMES].reset_index()

    held_out = hold_out_each_game(rows) if held_out is None else held_out
    nights = _with_line_totals(held_out).groupby(["date"] + KEYS + ["shares_track", "level"]).agg(
        actual=("is_late", "mean"), expected=("benchmark_plus_events", "mean"), stops=("is_late", "size"))
    nights = nights[nights["stops"] >= MIN_STOPS]
    errors = ((nights["actual"] - nights["expected"]) * 100).groupby(TYPE).quantile([LOW, HIGH]).unstack()
    out = out.join(errors, on=TYPE)
    out["low"] = (out["expected_pct_late"] + out.pop(LOW)).clip(0, 100)
    out["high"] = (out["expected_pct_late"] + out.pop(HIGH)).clip(0, 100)
    out["label"] = LABEL
    return out.drop(columns="level")
