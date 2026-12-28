"""Regression for the chance that a stop is late, and the risk score (Part 1).

Run from the command line to save risk_scores.csv and risk_scores_by_direction.csv
(after tag_events.py):
    python src/risk_model.py

Reuse in code:
    from risk_model import BASIC, IMPROVED, fit_model, model_rows, predict, score_table

Model: logistic regression. Every input is a category, so stops that share the
same inputs are counted together before fitting. That gives the same answer as
fitting on every stop, much faster.
"""

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import OneHotEncoder

from baseline import add_time_features
from delay_spread import INBOUND, OUTBOUND
from settings import HOLDOUT_START, PROCESSED_DIR
from weather import weather_group

# Inputs as first planned
BASIC = ["line", "station", "hour", "weekday", "peak", "weather"]
# Adds direction: each line and direction gets its own daily pattern, and each
# station can differ by direction
IMPROVED = BASIC + ["line_direction_hour", "station_direction"]

# The benchmark every later model must beat: the past average for the same place and hour
BENCHMARK = ["station", "day_type", "hour", "direction"]

# Risk levels, by predicted % of stops late
MEDIUM_FROM = 15
HIGH_FROM = 30


def model_rows(df):
    """Return usable stops after each train's first one, with the model inputs.

    First stops are left out because trains have not had time to become late yet.
    So stations are scored on trains arriving from elsewhere, and terminals such
    as New York Penn and Hoboken cannot be scored.
    """
    df = add_time_features(df)
    df["weather"] = weather_group(df)
    df = df[df["use_for_delay"] & ~df["is_first_stop"]].rename(columns={"to": "station"})
    df["hour"] = df["hour"].astype(int)
    df["weekday"] = df["weekday"].astype(str)
    df["peak"] = np.where(df["period"] == "off-peak", "off-peak", "peak")
    odd = pd.to_numeric(df["train_id"]) % 2 == 1
    df["direction"] = np.where(odd, OUTBOUND, INBOUND)
    df["line_direction_hour"] = (
        df["line"] + "|" + df["direction"] + "|" + df["day_type"] + "|" + df["hour"].astype(str))
    df["station_direction"] = df["station"] + "|" + df["direction"]
    return df


def count_cells(rows, inputs):
    """Late and total stops for each combination of inputs."""
    return rows.groupby(inputs)["is_late"].agg(late="sum", stops="size").reset_index()


def fit_model(cells, inputs):
    """Fit the logistic regression on counted cells. Returns (encoder, model)."""
    encoder = OneHotEncoder(handle_unknown="ignore").fit(cells[inputs])
    x = encoder.transform(cells[inputs])
    y = np.r_[np.ones(len(cells)), np.zeros(len(cells))]
    weight = np.r_[cells["late"], cells["stops"] - cells["late"]]
    model = LogisticRegression(max_iter=3000).fit(sparse.vstack([x, x]), y, sample_weight=weight)
    return encoder, model


def predict(fitted, rows, inputs):
    """Predicted chance (0 to 1) that each row is late."""
    encoder, model = fitted
    unique = rows[inputs].drop_duplicates()
    unique = unique.assign(chance=model.predict_proba(encoder.transform(unique))[:, 1])
    return rows[inputs].merge(unique, on=inputs, how="left")["chance"].to_numpy()


def factor_effect(fitted, cells, inputs, factor):
    """Predicted % late if every stop had each value of one factor, all else unchanged."""
    out = {}
    for value in sorted(cells[factor].unique()):
        chance = predict(fitted, cells.assign(**{factor: value}), inputs)
        out[value] = np.average(chance, weights=cells["stops"]) * 100
    return pd.Series(out, name="predicted_pct_late")


def place_effect(fitted, cells, by):
    """Predicted % late for each line or station if all had the same mix of hours,
    weekdays and weather. For the BASIC model only.

    Line and station are moved together, because a station only exists on its lines.
    """
    encoder, model = fitted
    effects = dict(zip(encoder.get_feature_names_out(), model.coef_[0]))

    def add_up(frame, columns):
        return sum(frame[c].map(lambda v, c=c: effects[f"{c}_{v}"]) for c in columns).to_numpy()

    times = cells.groupby(BASIC[2:])["stops"].sum().reset_index()
    places = cells.groupby(BASIC[:2])["stops"].sum().reset_index()
    chance = expit(model.intercept_[0] + add_up(places, BASIC[:2])[:, None]
                   + add_up(times, BASIC[2:])[None, :])
    places["predicted"] = chance @ (times["stops"] / times["stops"].sum()).to_numpy() * 100
    weighted = places["predicted"] * places["stops"]
    return (weighted.groupby(places[by]).sum() / places.groupby(by)["stops"].sum()).rename("predicted_pct_late")


def risk_level(pct_late):
    """Turn predicted % late into low, medium or high."""
    return pd.cut(pct_late, [-np.inf, MEDIUM_FROM, HIGH_FROM, np.inf], right=False,
                  labels=["low", "medium", "high"])


def score_table(fitted, rows, inputs, min_stops=100, by=("station", "day_type", "hour")):
    """Risk score by station, day type and hour (or any other `by`), for normal weather.

    Each station and hour uses its own usual mix of lines, directions and
    weekdays. Those with fewer than min_stops stops are left out.
    """
    by = list(by)
    cells = count_cells(rows, list(dict.fromkeys(by + inputs)))
    cells["expected"] = predict(fitted, cells.assign(weather="normal"), inputs) * cells["stops"]
    table = cells.groupby(by)[["stops", "late", "expected"]].sum().reset_index()
    table = table[table["stops"] >= min_stops]
    table["predicted_pct_late"] = table.pop("expected") / table["stops"] * 100
    table["actual_pct_late"] = table.pop("late") / table["stops"] * 100
    table["risk"] = risk_level(table["predicted_pct_late"])
    return table.reset_index(drop=True)


def past_average(train, rows, by=BENCHMARK):
    """Benchmark: each row's chance is how often stops with the same `by` were late in train."""
    rate = train.groupby(by)["is_late"].mean().rename("chance").reset_index()
    found = rows[by].merge(rate, on=by, how="left")["chance"]
    return found.fillna(train["is_late"].mean()).to_numpy()


def main(out_dir=PROCESSED_DIR, train_before=HOLDOUT_START):
    tagged = pd.read_csv(
        Path(out_dir) / "tagged.csv",
        usecols=["date", "train_id", "from", "to", "scheduled_time", "delay_minutes", "line",
                 "use_for_delay", "rain_day", "heavy_rain", "snow_day", "extreme_heat"],
        dtype={"train_id": str},
        parse_dates=["date", "scheduled_time"],
    )
    train = model_rows(tagged[tagged["date"] < train_before])
    if train.empty:
        raise ValueError(f"No usable data before {train_before}; choose a later training cutoff")
    fitted = fit_model(count_cells(train, IMPROVED), IMPROVED)
    scores = score_table(fitted, train, IMPROVED)
    out_path = Path(out_dir) / "risk_scores.csv"
    scores.round(1).to_csv(out_path, index=False)
    print(f"Trained on {len(train):,} stops, {train['date'].min():%Y-%m-%d} to {train['date'].max():%Y-%m-%d}")
    print(pd.crosstab(scores["day_type"], scores["risk"]).to_string())
    print(f"\nSaved {len(scores):,} scores to {out_path}")
    # The same scores split by direction, for matching single trains (src/live/score_live.py)
    by_direction = score_table(fitted, train, IMPROVED, by=BENCHMARK)
    out_path = out_path.with_name("risk_scores_by_direction.csv")
    by_direction.round(1).to_csv(out_path, index=False)
    print(f"Saved {len(by_direction):,} scores to {out_path}")


if __name__ == "__main__":
    main()
