"""Build data-processed/events.csv: one row per NFL home game at MetLife Stadium.

Run from the command line:
    python src/build_events.py

Regular-season games come from every <team>_<season>_schedule.csv in the input
folder. Kickoff times, preseason games, and games missing from those CSVs were
looked up online and are listed below; add to those lists for a new season.
Kickoffs are scheduled Eastern times, not actual start times.
"""

import csv
from pathlib import Path

import pandas as pd

from settings import PROCESSED_DIR, RAW_DIR

TEAMS = {"giants": "New York Giants", "jets": "New York Jets"}

OPPONENTS = {
    "ARI": "Arizona Cardinals", "BUF": "Buffalo Bills", "CHI": "Chicago Bears",
    "CLE": "Cleveland Browns", "DAL": "Dallas Cowboys", "DEN": "Denver Broncos",
    "GNB": "Green Bay Packers", "IND": "Indianapolis Colts",
    "JAX": "Jacksonville Jaguars", "MIA": "Miami Dolphins",
    "MIN": "Minnesota Vikings", "NOR": "New Orleans Saints",
    "NWE": "New England Patriots", "NYG": "New York Giants",
    "NYJ": "New York Jets", "OAK": "Oakland Raiders",
    "PHI": "Philadelphia Eagles", "PIT": "Pittsburgh Steelers",
    "TAM": "Tampa Bay Buccaneers", "TEN": "Tennessee Titans",
    "WAS": "Washington Redskins",
}

# Looked up: date, home team, opponent, season, game type
LOOKED_UP_GAMES = [
    ("2018-08-09", "New York Giants", "Cleveland Browns", 2018, "preseason"),
    ("2018-08-10", "New York Jets", "Atlanta Falcons", 2018, "preseason"),
    ("2018-08-24", "New York Jets", "New York Giants", 2018, "preseason"),
    ("2018-08-30", "New York Giants", "New England Patriots", 2018, "preseason"),
    ("2019-08-08", "New York Giants", "New York Jets", 2019, "preseason"),
    ("2019-08-16", "New York Giants", "Chicago Bears", 2019, "preseason"),
    ("2019-08-24", "New York Jets", "New Orleans Saints", 2019, "preseason"),
    ("2019-08-29", "New York Jets", "Philadelphia Eagles", 2019, "preseason"),
    # Missing because jets_2018_schedule.csv stops after 2018-11-04
    ("2018-11-11", "New York Jets", "Buffalo Bills", 2018, "regular"),
    ("2018-11-25", "New York Jets", "New England Patriots", 2018, "regular"),
    ("2018-12-15", "New York Jets", "Houston Texans", 2018, "regular"),
    ("2018-12-23", "New York Jets", "Green Bay Packers", 2018, "regular"),
    # Missing because giants_2019_schedule.csv stops after 2019-12-15
    ("2019-12-29", "New York Giants", "Philadelphia Eagles", 2019, "regular"),
]

# Looked up: scheduled kickoff, Eastern, 24-hour clock
KICKOFFS = {
    "2018-08-09": "19:00", "2018-08-10": "19:30", "2018-08-24": "19:30",
    "2018-08-30": "19:00", "2018-09-09": "13:00", "2018-09-16": "13:00",
    "2018-09-30": "16:25", "2018-10-07": "13:00", "2018-10-11": "20:20",
    "2018-10-14": "13:00", "2018-10-21": "13:00", "2018-10-28": "13:00",
    "2018-11-11": "13:00", "2018-11-18": "13:00", "2018-11-25": "13:00",
    "2018-12-02": "13:00", "2018-12-15": "16:30", "2018-12-16": "13:00",
    "2018-12-23": "13:00", "2018-12-30": "13:00",
    "2019-08-08": "19:00", "2019-08-16": "19:30", "2019-08-24": "19:30",
    "2019-08-29": "19:00", "2019-09-08": "13:00", "2019-09-15": "13:00",
    "2019-09-16": "20:15", "2019-09-29": "13:00", "2019-10-06": "13:00",
    "2019-10-13": "16:25", "2019-10-20": "13:00", "2019-10-21": "20:15",
    "2019-11-04": "20:15", "2019-11-10": "13:00", "2019-11-24": "13:00",
    "2019-12-01": "13:00", "2019-12-08": "13:00", "2019-12-15": "13:00",
    "2019-12-22": "13:00", "2019-12-29": "16:25",
}


def read_home_games(path):
    """Return the home games in one schedule CSV, skipping its extra headers."""
    team, season = path.stem.split("_")[:2]
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    start = next(i for i, row in enumerate(rows) if row and row[0] == "Rk")
    # Columns: Rk, Gtm, Week, Date, Day, (blank or "@"), Opp, ...
    # Rows without a date (such as season totals) are skipped.
    return [
        {
            "date": row[3],
            "home_team": TEAMS[team],
            "opponent": OPPONENTS[row[6]],
            "season": int(season),
            "game_type": "regular",
            "game_source": path.name,
        }
        for row in rows[start + 1:]
        if len(row) > 6 and row[3] and row[5].strip() != "@"
    ]


def build_events(raw_dir=RAW_DIR):
    paths = [p for team in TEAMS for p in sorted(Path(raw_dir).glob(f"{team}_*_schedule.csv"))]
    if not paths:
        raise FileNotFoundError(f"No schedule files (giants_YYYY_schedule.csv) found in {raw_dir}")
    games = []
    for path in paths:
        games += read_home_games(path)

    # If a schedule CSV is later completed, its row wins over the looked-up one.
    known = {(g["date"], g["home_team"]) for g in games}
    for date, home, opponent, season, game_type in LOOKED_UP_GAMES:
        if (date, home) not in known:
            games.append({
                "date": date, "home_team": home, "opponent": opponent,
                "season": season, "game_type": game_type,
                "game_source": "looked up",
            })

    df = pd.DataFrame(games).sort_values("date", ignore_index=True)
    # One stadium, so two games on one date would mean a double count.
    if df["date"].duplicated().any():
        raise ValueError(f"Duplicate dates:\n{df[df['date'].duplicated(keep=False)]}")
    df["kickoff_et"] = df["date"].map(KICKOFFS)
    df["day_of_week"] = pd.to_datetime(df["date"]).dt.day_name()
    return df[["date", "day_of_week", "home_team", "opponent", "season",
               "game_type", "kickoff_et", "game_source"]]


def main(raw_dir=RAW_DIR, out_dir=PROCESSED_DIR):
    df = build_events(raw_dir)
    out_path = Path(out_dir) / "events.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False)
    print(df.to_string(index=False))
    print(f"\nSaved {len(df)} games to {out_path}")
    print("Missing kickoff times:", df["kickoff_et"].isna().sum())


if __name__ == "__main__":
    main()
