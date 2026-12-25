"""Add MetLife game information to the risk model (Part 2).

Reuse in code:
    from event_model import add_event_features, SEPARATE, COMBINED

Both versions are the risk_model.py regression with extra inputs, so they are fitted
with count_cells, fit_model and predict from that module.
"""

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from risk_model import BENCHMARK, IMPROVED, past_average

# These lines share track with the Meadowlands shuttle through Secaucus Lower Level
SHUTTLE_LINES = ["Main Line", "Bergen County Line", "Pascack Valley Line"]
GAME_WINDOWS = ["pre_event", "during", "post_event"]

# Each event feature has one effect, the same on every line. shares_track is fixed by
# the line, so here it cannot add anything the line input does not already say.
SEPARATE = IMPROVED + ["is_event_day", "event_window", "weeknight_game", "shares_track"]
# One effect for each mix of window, weeknight or weekend, and shared track or not
COMBINED = IMPROVED + ["event_group"]


def add_event_features(rows):
    """Add the event inputs to the output of risk_model.model_rows."""
    rows = rows.copy()
    weeknight = rows["is_event_day"] & (rows["day_type"] == "weekday")
    rows["weeknight_game"] = weeknight
    rows["shares_track"] = rows["line"].isin(SHUTTLE_LINES)
    game = np.where(weeknight, "weeknight", "weekend")
    track = np.where(rows["shares_track"], "shared track", "other lines")
    rows["event_group"] = (rows["event_window"] + "|" + game + "|" + track).where(
        rows["is_event_day"], "no event")
    return rows


def _log_odds(chance):
    chance = np.clip(chance, 0.005, 0.995)
    return np.log(chance / (1 - chance))


def _inputs(start, event_group, groups):
    return np.column_stack([start] + [event_group == g for g in groups]).astype(float)


def _fit_shifts(start, event_group, late):
    """Logistic regression of late on the starting log odds and the event groups."""
    groups = sorted(set(event_group) - {"no event"})
    cells = pd.DataFrame({"start": start.round(3), "group": event_group, "late": late}).groupby(
        ["group", "start"])["late"].agg(late="sum", stops="size").reset_index()
    x = _inputs(cells["start"], cells["group"], groups)
    y = np.r_[np.ones(len(cells)), np.zeros(len(cells))]
    weight = np.r_[cells["late"], cells["stops"] - cells["late"]]
    return groups, LogisticRegression(max_iter=3000).fit(np.vstack([x, x]), y, sample_weight=weight)


def fit_benchmark_plus_events(train):
    """Start from the past average and learn only how much each event group shifts it.

    The past average here is measured on training days without a game, so the event
    shift is not already partly inside it.
    """
    normal = train.loc[~train["is_event_day"], BENCHMARK + ["is_late"]]
    start = _log_odds(past_average(normal, train))
    return normal, *_fit_shifts(start, train["event_group"].to_numpy(), train["is_late"].to_numpy())


def predict_benchmark_plus_events(fitted, rows):
    normal, groups, model = fitted
    start = _log_odds(past_average(normal, rows))
    return model.predict_proba(_inputs(start, rows["event_group"].to_numpy(), groups))[:, 1]


def hold_out_each_game(rows):
    """Predict the game windows of every game from all the other days, one game at a time.

    Returns those stops with `benchmark` and `benchmark_plus_events` chances. Unlike the
    Nov to Dec 2019 test, this also uses later dates to predict earlier games.
    """
    start = _log_odds(past_average(rows[~rows["is_event_day"]], rows))
    group, late, dates = (rows[c].to_numpy() for c in ["event_group", "is_late", "date"])
    counts = rows.groupby(BENCHMARK)["is_late"].agg(["sum", "size"])
    out = []
    for date, game in rows[rows["is_event_day"]].groupby("date"):
        others = dates != np.datetime64(date)
        groups, model = _fit_shifts(start[others], group[others], late[others])
        rest = counts.sub(game.groupby(BENCHMARK)["is_late"].agg(["sum", "size"]), fill_value=0)
        rate = (rest["sum"] / rest["size"]).rename("benchmark")
        shifted = model.predict_proba(_inputs(start[~others], group[~others], groups))[:, 1]
        game = game.assign(benchmark_plus_events=shifted).join(rate, on=BENCHMARK)
        game["benchmark"] = game["benchmark"].fillna(late[others].mean())
        out.append(game[game["event_window"].isin(GAME_WINDOWS)])
    return pd.concat(out)


def brier_by_day(rows, chances):
    """Squared error summed by day for each method, plus the number of stops.

    chances: {method name: predicted chance for every row}
    """
    late = rows["is_late"].to_numpy(dtype=float)
    errors = pd.DataFrame({name: (chance - late) ** 2 for name, chance in chances.items()})
    errors["stops"] = 1
    return errors.groupby(rows["date"].to_numpy()).sum()


def brier_change(by_day, method, baseline, draws=5000, seed=0):
    """Brier score of method minus baseline, with a 95% interval from resampling days.

    Negative means method is better. Days are resampled, not stops, because stops on
    the same day share the same problems.
    """
    values = by_day[[method, baseline, "stops"]].to_numpy()
    picks = np.random.default_rng(seed).integers(0, len(values), (draws, len(values)))
    totals = values[picks].sum(axis=1)
    resampled = (totals[:, 0] - totals[:, 1]) / totals[:, 2]
    whole = values.sum(axis=0)
    return (whole[0] - whole[1]) / whole[2], *np.percentile(resampled, [2.5, 97.5])
