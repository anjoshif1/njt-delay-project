"""Tidy tables behind the dashboard, saved as Power BI-ready CSVs.

    python src/dashboard_tables.py

Needs, in data-processed/: the outputs of run_pipeline.py and build_boardings.py, plus
delay_spread.csv (notebook 05), cost_of_delay.csv (07), event_forecast.csv (08) and
event_cost.csv (10). build_dashboard.py reads the same CSVs, so the web page and Power BI
always show the same numbers.
"""

from pathlib import Path

import pandas as pd

from baseline import add_time_features, delay_summary
from delay_spread import OUTBOUND
from event_cost import per_game_summary, season_total
from event_effect import compare_games, effect_table
from event_forecast import ALL_STATIONS
from event_model import SHUTTLE_LINES
from settings import COST_QUOTED, COST_QUOTED_RANGE, PROCESSED_DIR, VALUE_OF_TIME, VALUE_OF_TIME_WAITING
from tag_events import MIXED_CAUSE_DAYS

MIN_STATION_SHARE = 0.01   # a line must make 1% of a station's stops to be listed there
PASCACK_TRAINS = {"1647": "outbound", "1636": "inbound"}
WINDOW_NAMES = {"earlier": "Earlier that day", "pre_event": "Before kickoff",
                "during": "During the game", "post_event": "After the game"}
WINDOW_ORDER = {"earlier": 0, "pre_event": 1, "during": 2, "post_event": 3}


def load_tagged(folder):
    df = pd.read_csv(
        Path(folder) / "tagged.csv",
        usecols=["date", "train_id", "stop_sequence", "from", "to", "scheduled_time", "delay_minutes", "line",
                 "use_for_delay", "is_event_day", "kickoff_time", "minutes_from_kickoff", "event_window",
                 "is_comparison_day"],
        dtype={"train_id": str},
        parse_dates=["date", "scheduled_time", "kickoff_time"],
    )
    return add_time_features(df)


def add_window_names(table):
    return table.assign(window=table["window"].map(WINDOW_NAMES), window_order=table["window"].map(WINDOW_ORDER))


def line_summary(df):
    """Share of stops late by line, over all days, as in notebook 04."""
    parts = [delay_summary(df, "line").reset_index().assign(period="All day", period_order=1)]
    for order, period in enumerate(["AM peak", "PM peak"], 2):
        parts.append(delay_summary(df[df["period"] == period], "line").reset_index()
                     .assign(period=period, period_order=order))
    return pd.concat(parts)[["line", "period", "period_order", "stops", "avg_delay", "median_delay", "pct_late"]].rename(
        columns={"stops": "stops_measured", "avg_delay": "avg_delay_min", "median_delay": "median_delay_min",
                 "pct_late": "pct_stops_late"})


def headline_numbers(df, cost):
    overall = delay_summary(df.assign(network="All lines"), "network").iloc[0]
    by_period = delay_summary(df, "period")["pct_late"]
    lost = cost["rider_hours_per_weekday"].sum() * 60 / cost["weekday_trips"].sum()
    rows = [
        ("pct_stops_late", overall["pct_late"], "percent", "Share of all measured stops 6+ minutes late"),
        ("pct_stops_late_am_peak", by_period["AM peak"], "percent", "Same, weekdays 6:00-9:59 am"),
        ("pct_stops_late_pm_peak", by_period["PM peak"], "percent", "Same, weekdays 4:00-6:59 pm"),
        ("avg_delay_min", overall["avg_delay"], "minutes", "Average delay per measured stop"),
        ("stops_measured", overall["stops"], "count", "Stops used for delay averages"),
        ("days_covered", df["date"].nunique(), "count", "Days in the data"),
        ("cost_per_year_main", COST_QUOTED * 1e6, "dollars", "Yearly weekday cost of delay to quote"),
        ("cost_per_year_low", COST_QUOTED_RANGE[0] * 1e6, "dollars", "Low end of the range to quote"),
        ("cost_per_year_high", COST_QUOTED_RANGE[1] * 1e6, "dollars", "High end of the range to quote"),
        ("min_lost_per_trip", lost, "minutes", "Average delay on one weekday rider trip"),
    ]
    return pd.DataFrame(rows, columns=["metric", "value", "unit", "description"])


def station_table(df, spread):
    """One row per station and line, in travel order away from the city terminal."""
    counts = df.groupby(["line", "to"]).size().rename("stops").rename_axis(["line", "station"]).reset_index()
    counts = counts[counts["stops"] >= MIN_STATION_SHARE * counts.groupby("station")["stops"].transform("sum")]
    position = spread[spread["direction"] == OUTBOUND][["line", "station", "position"]]
    out = counts.merge(position, on=["line", "station"])
    missing = set(spread["station"]) - set(out["station"])
    if missing:
        raise ValueError(f"Stations without a line: {sorted(missing)}")
    out = out.sort_values(["line", "position"])
    out["station_order"] = out.groupby("line").cumcount() + 1
    out["station_line_key"] = out["station"] + " | " + out["line"]
    return out[["station_line_key", "station", "line", "station_order"]]


def station_hour_risk(scores):
    out = scores.rename(columns={"stops": "stops_measured", "predicted_pct_late": "predicted_pct_stops_late",
                                 "actual_pct_late": "actual_pct_stops_late", "risk": "risk_level"})
    out["risk_order"] = out["risk_level"].map({"low": 1, "medium": 2, "high": 3})
    out["hour_order"] = (out["hour"] - 4) % 24   # a service day starts at 4 am
    return out


def delay_starting_points(spread):
    out = spread[spread["first_late"] > 0]
    out = out.assign(station_line_key=out["station"] + " | " + out["line"],
                     pct_of_all_delay_starts=out["first_late"] / spread["first_late"].sum() * 100)
    return out.rename(columns={
        "first_late": "delay_starts", "share_of_starts": "pct_of_line_direction_starts",
        "chance": "pct_on_time_trains_turning_late", "added_delay": "avg_min_added_since_last_stop"})[
        ["station_line_key", "station", "line", "direction", "delay_starts", "pct_of_all_delay_starts",
         "pct_of_line_direction_starts", "pct_on_time_trains_turning_late", "avg_min_added_since_last_stop"]]


def cost_by_line(cost):
    out = cost.rename(columns={"minutes_per_trip": "delay_min_per_trip", "dollars_per_year": "cost_per_year_usd",
                               "dollars_per_year_high": "cost_per_year_high_case_usd"})
    out["pct_of_total_cost"] = out["cost_per_year_usd"] / out["cost_per_year_usd"].sum() * 100
    return out.sort_values("cost_per_year_usd", ascending=False)


def without_mixed_days(table):
    return table[~table["date"].isin(pd.to_datetime(list(MIXED_CAUSE_DAYS)))]


def both_versions(make, table):
    """The same table with every game, and without the mixed-cause days."""
    return pd.concat([make(table).assign(games_included="All games"),
                      make(without_mixed_days(table)).assign(games_included="Without mixed-cause days")])


def event_effects(per_game):
    out = add_window_names(both_versions(lambda t: effect_table(t).reset_index(), per_game))
    out["shares_stadium_track"] = out["line"].isin(SHUTTLE_LINES)
    return out.rename(columns={
        "day_type": "game_type", "event_delay": "game_day_delay_min", "normal_delay": "normal_day_delay_min",
        "extra_delay": "extra_delay_min", "median_extra": "median_extra_delay_min",
        "extra_pct_late": "extra_pct_points_late", "ci_low": "extra_delay_low_min",
        "ci_high": "extra_delay_high_min"})[
        ["games_included", "line", "shares_stadium_track", "game_type", "window", "window_order", "games",
         "game_day_delay_min", "normal_day_delay_min", "extra_delay_min", "extra_delay_low_min",
         "extra_delay_high_min", "median_extra_delay_min", "extra_pct_points_late", "evidence"]]


def game_day_forecast(forecast):
    out = add_window_names(forecast)
    out["is_whole_line"] = out["station"] == ALL_STATIONS
    return out.rename(columns={
        "game": "game_type", "shares_track": "shares_stadium_track", "expected_pct_late": "expected_pct_stops_late",
        "normal_pct_late": "normal_day_pct_stops_late", "low": "range_low_pct", "high": "range_high_pct"})[
        ["line", "station", "is_whole_line", "shares_stadium_track", "game_type", "window", "window_order",
         "normal_day_pct_stops_late", "expected_pct_stops_late", "range_low_pct", "range_high_pct", "past_games",
         "past_stops", "label"]]


def event_cost(costs):
    """Extra cost to regular riders: per weeknight game, per weekend game and per season."""
    def make(games):
        per_game = per_game_summary(games)
        season = season_total(per_game, seasons=games["date"].dt.year.nunique())
        rows = per_game.loc[["weeknight", "weekend"], ["games", "rider_hours", "hours_low", "hours_high"]].astype(float)
        rows.index = ["One weeknight game", "One weekend game"]
        rows.loc["One season"] = season[rows.columns]
        return rows.rename_axis("scope").reset_index()

    out = both_versions(make, costs)
    out["scope_order"] = out["scope"].map({"One weeknight game": 1, "One weekend game": 2, "One season": 3})
    for name, hours in [("extra_cost_usd", "rider_hours"), ("extra_cost_low_usd", "hours_low"),
                        ("extra_cost_high_usd", "hours_high")]:
        out[name] = out[hours] * VALUE_OF_TIME
    out["extra_cost_high_case_usd"] = out["rider_hours"] * VALUE_OF_TIME_WAITING
    return out.rename(columns={"rider_hours": "extra_rider_hours", "hours_low": "extra_rider_hours_low",
                               "hours_high": "extra_rider_hours_high"})


def pascack_monday_trains(df):
    """Delay by stop for the two late trains on Monday game nights vs. normal Mondays."""
    df = df[df["train_id"].isin(PASCACK_TRAINS) & (df["line"] == "Pascack Valley Line") & df["use_for_delay"]
            & (df["date"].dt.day_name() == "Monday")]
    games = df[df["is_event_day"]]
    normal = df[df["is_comparison_day"] & df["date"].dt.year.isin(games["date"].dt.year.unique())]
    by = ["train_id", "to"]
    nights = games.groupby(["date"] + by)["delay_minutes"].mean().reset_index()
    nights["night"] = nights.pop("date").dt.strftime("%Y-%m-%d")
    usual = normal.groupby(by).agg(delay_minutes=("delay_minutes", "mean"), nights=("date", "nunique")).reset_index()
    out = pd.concat([nights.assign(night_type="Game night", nights=1),
                     usual.assign(night_type="Normal Mondays", night="Average of normal Mondays")])
    order = df.groupby(by)["stop_sequence"].median().rename("stop_order").reset_index()
    out = out.merge(order, on=by).sort_values(["train_id", "night_type", "night", "stop_order"])
    out["stop_order"] = out["stop_order"].astype(int)
    out["direction"] = out["train_id"].map(PASCACK_TRAINS)
    return out.rename(columns={"to": "station", "delay_minutes": "delay_min", "nights": "nights_averaged"})[
        ["train_id", "direction", "night_type", "night", "stop_order", "station", "delay_min", "nights_averaged"]]


def build_tables(folder=PROCESSED_DIR):
    """All dashboard tables, as {name: DataFrame}."""
    folder = Path(folder)
    df = load_tagged(folder)
    spread = pd.read_csv(folder / "delay_spread.csv")
    cost = pd.read_csv(folder / "cost_of_delay.csv")
    stations = station_table(df, spread)
    lines = pd.DataFrame({"line": sorted(stations["line"].unique())})
    lines["shares_stadium_track"] = lines["line"].isin(SHUTTLE_LINES)
    return {
        "lines": lines,
        "stations": stations,
        "headline_numbers": headline_numbers(df, cost),
        "line_summary": line_summary(df),
        "station_hour_risk": station_hour_risk(pd.read_csv(folder / "risk_scores.csv")),
        "delay_starting_points": delay_starting_points(spread),
        "cost_by_line": cost_by_line(cost),
        "event_effects": event_effects(compare_games(df)),
        "game_day_forecast": game_day_forecast(pd.read_csv(folder / "event_forecast.csv")),
        "event_cost": event_cost(pd.read_csv(folder / "event_cost.csv", parse_dates=["date"])),
        "pascack_monday_trains": pascack_monday_trains(df),
    }


def main(folder=PROCESSED_DIR):
    out_dir = Path(folder) / "powerbi"
    out_dir.mkdir(exist_ok=True)
    for name, table in build_tables(folder).items():
        table.round(4).to_csv(out_dir / f"{name}.csv", index=False)
        print(f"{name}.csv: {len(table):,} rows")
    print(f"Saved to {out_dir}")
    return out_dir


if __name__ == "__main__":
    main()
