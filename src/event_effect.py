"""Compare each MetLife game day with matched normal days (Part 2).

Reuse in code:
    from event_effect import compare_games, effect_table

For each game, the normal days are comparison days with the same weekday in the same
year. They are given the game's kickoff time, so each window covers the same clock
hours. Every game counts equally, because stops on one game day are not independent.
"""

import numpy as np
import pandas as pd
from scipy import stats

from baseline import LATE_MINUTES
from tag_events import PRE_START, assign_window

# `earlier` is more than 3 hours before kickoff. It is a check: a game should have
# little effect that early, so differences there show the size of ordinary noise.
WINDOWS = ["earlier", "pre_event", "during", "post_event"]
DAY_TYPES = ["weeknight", "weekend"]

MIN_COVERAGE = 0.5   # share of the usual usable rows a game needs to be included
NOISE_MINUTES = 1.0  # smaller differences also appear in the `earlier` check
MIN_GAMES = 8        # with fewer games, the evidence column says so


def window_labels(minutes):
    return assign_window(minutes).mask(minutes < PRE_START, "earlier")


def compare_games(df):
    """One row per game, line and window: game-day delay, normal delay and the difference.

    df needs the tagged.csv columns. Only use_for_delay rows count.
    """
    usable = df[df["use_for_delay"]].assign(late=lambda d: (d["delay_minutes"] >= LATE_MINUTES) * 100.0)
    normal = usable[usable["is_comparison_day"]]
    results = []
    for (date, kickoff), game in usable[usable["is_event_day"]].groupby(["date", "kickoff_time"]):
        match = normal[(normal["date"].dt.day_of_week == date.day_of_week)
                       & (normal["date"].dt.year == date.year)]
        minutes = (match["scheduled_time"] - match["date"] - (kickoff - date)).dt.total_seconds() / 60
        event = (game.assign(window=window_labels(game["minutes_from_kickoff"]))
                 .groupby(["line", "window"])
                 .agg(event_delay=("delay_minutes", "mean"), event_pct_late=("late", "mean"),
                      event_rows=("late", "size")))
        usual = (match.assign(window=window_labels(minutes))
                 .groupby(["line", "window"])
                 .agg(normal_delay=("delay_minutes", "mean"), normal_pct_late=("late", "mean"),
                      normal_rows=("late", "size"), normal_days=("date", "nunique")))
        both = usual.join(event).reset_index()
        both.insert(0, "date", date)
        both.insert(1, "day_type", "weekend" if date.day_of_week >= 5 else "weeknight")
        results.append(both)
    out = pd.concat(results, ignore_index=True)
    out = out[out["window"].isin(WINDOWS)]
    out["enough_data"] = out["event_rows"].fillna(0) >= MIN_COVERAGE * out["normal_rows"] / out["normal_days"]
    out["extra_delay"] = out["event_delay"] - out["normal_delay"]
    out["extra_pct_late"] = out["event_pct_late"] - out["normal_pct_late"]
    return out


def effect_table(per_game):
    """Average over games by day type, line and window, with a 95% interval across games.

    evidence    clear    the interval excludes zero and the effect is NOISE_MINUTES or more
                hint     the interval excludes zero but the effect is smaller than that
                unclear  the interval includes zero
                too few games   fewer than MIN_GAMES
    """
    grouped = per_game[per_game["enough_data"]].groupby(["day_type", "line", "window"])
    out = grouped.agg(games=("date", "nunique"), event_delay=("event_delay", "mean"),
                      normal_delay=("normal_delay", "mean"), extra_delay=("extra_delay", "mean"),
                      median_extra=("extra_delay", "median"), extra_pct_late=("extra_pct_late", "mean"))
    margin = stats.t.ppf(0.975, out["games"] - 1) * grouped["extra_delay"].sem()
    out["ci_low"], out["ci_high"] = out["extra_delay"] - margin, out["extra_delay"] + margin
    excludes_zero = (out["ci_low"] > 0) | (out["ci_high"] < 0)
    out["evidence"] = np.select(
        [out["games"] < MIN_GAMES, excludes_zero & (out["extra_delay"].abs() >= NOISE_MINUTES), excludes_zero],
        ["too few games", "clear", "hint"], default="unclear")
    lines = sorted(per_game["line"].unique())
    order = pd.MultiIndex.from_product([DAY_TYPES, lines, WINDOWS], names=out.index.names)
    return out.reindex(order[order.isin(out.index)])
