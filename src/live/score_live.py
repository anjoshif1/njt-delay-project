"""Compare the latest live snapshot with the 2018-2019 risk scores.

    python src/live/score_live.py                       newest file in data-raw/live
    python src/live/score_live.py --file some/pull.csv

Each live train is matched to the predicted share of late stops for the same station, day type
(weekday or weekend), hour and direction. Only trains already under way are compared, because
a train that has not left yet usually shows 0 minutes late, which is not a reading. Trains at their first
stop are left out too, as they are in the model.

Saves data-processed/live_snapshot.csv and live_snapshot.json (read by build_dashboard.py).
"""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from baseline import LATE_MINUTES
from risk_levels import BENCHMARK, risk_level
from settings import PROCESSED_DIR, RAW_DIR, ROOT

SCORES = PROCESSED_DIR / "risk_scores_by_direction.csv"
# Small published copy for the daily GitHub run, which has no data-processed (see export_lookup.py)
LOOKUP = ROOT / "live" / "risk_lookup.csv"
FIRST_STOP = 0  # station_position when the train starts at this station
# The historical service day runs past midnight, so a 12:30 am train counts with the day before
SERVICE_DAY_STARTS = pd.Timedelta(hours=4)


def match_scores(live, scores):
    """Add day type, hour and the predicted late share to each live train."""
    live = live.copy()
    service_day = (live["scheduled_time"] - SERVICE_DAY_STARTS).dt.day_of_week
    live["day_type"] = (service_day >= 5).map({True: "weekend", False: "weekday"})
    live["hour"] = live["scheduled_time"].dt.hour
    live = live.merge(scores[BENCHMARK + ["predicted_pct_late"]], on=BENCHMARK, how="left", validate="many_to_one")
    live["compared"] = (live["under_way"] & ~live["is_cancelled"] & live["delay_minutes"].notna()
                        & live["station_position"].ne(FIRST_STOP))
    return live


def summarize(live):
    """One row per station. Live and predicted figures cover the same trains."""
    rows = []
    for station, trains in live.groupby("station", sort=False):
        now = trains[trains["compared"] & trains["predicted_pct_late"].notna()]
        predicted = now["predicted_pct_late"].mean()
        rows.append({
            "station": station,
            "trains_seen": len(trains),
            "trains_cancelled": int(trains["is_cancelled"].sum()),
            "trains_compared": len(now),
            "trains_late_now": int((now["delay_minutes"] >= LATE_MINUTES).sum()),
            "live_pct_late": (now["delay_minutes"] >= LATE_MINUTES).mean() * 100 if len(now) else None,
            "live_avg_delay_min": now["delay_minutes"].mean(),
            "predicted_pct_late": predicted,
            "risk_level": str(risk_level(pd.Series([predicted]))[0]) if len(now) else None,
        })
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description="Compare a live snapshot with the historical risk scores.")
    parser.add_argument("--file", type=Path, help="snapshot to score (default: the newest one)")
    path = parser.parse_args().file or max((RAW_DIR / "live").glob("*.csv"), default=None)
    if path is None or not path.exists():
        sys.exit("No live snapshot found. Run python src/live/fetch_live.py first.")
    scores_path = SCORES if SCORES.exists() else LOOKUP
    if not scores_path.exists():
        sys.exit("No scores by direction found. Run python src/risk_model.py first.")
    PROCESSED_DIR.mkdir(exist_ok=True)

    live = match_scores(pd.read_csv(path, parse_dates=["scheduled_time", "pulled_at"]), pd.read_csv(scores_path))
    table = summarize(live).round(1)
    pulled_at = live["pulled_at"].iloc[0]
    table.insert(0, "pulled_at", pulled_at)
    table.to_csv(PROCESSED_DIR / "live_snapshot.csv", index=False)
    stations = json.loads(table.drop(columns="pulled_at").to_json(orient="records"))
    (PROCESSED_DIR / "live_snapshot.json").write_text(
        json.dumps({"pulled_at": f"{pulled_at:%Y-%m-%dT%H:%M}", "stations": stations}, indent=1), encoding="utf-8")

    print(f"Snapshot {path.name}, pulled {pulled_at:%A, %B %d, %Y at %I:%M %p} Eastern")
    print(f"Scores from {scores_path.relative_to(ROOT).as_posix()}")
    print(table.drop(columns="pulled_at").to_string(index=False, na_rep="-"))
    missing = live[live["compared"] & live["predicted_pct_late"].isna()]
    print("\nTrains under way without a historical score:",
          ", ".join(f"{t.train_id} at {t.station}" for t in missing.itertuples()) or "none")
    print("Saved live_snapshot.csv and live_snapshot.json in data-processed")


if __name__ == "__main__":
    main()
