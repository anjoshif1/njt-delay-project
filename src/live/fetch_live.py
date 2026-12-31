"""Save one snapshot of the live departure boards at five NJ TRANSIT stations.

    python src/live/fetch_live.py

Needs NJT_USERNAME and NJT_PASSWORD, as environment variables (the daily GitHub run) or in a
file called .env in the project folder (on your own computer).
One run makes one call per station. The login token is kept in .njt_token.json and reused
until NJ TRANSIT rejects it, because only a few new tokens are allowed per day.
See README.md in this folder for the calls and limits.
"""

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests
from dotenv import dotenv_values

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from clean import LINE_NAMES
from delay_spread import INBOUND, OUTBOUND
from settings import PROCESSED_DIR, RAW_DIR, ROOT

API = "https://raildata.njtransit.com/api/TrainData/"
TOKEN_FILE = ROOT / ".njt_token.json"
LIVE_DIR = RAW_DIR / "live"
EASTERN = ZoneInfo("America/New_York")
MAX_NEW_TOKENS_PER_DAY = 3

# Station name in data-processed -> NJ TRANSIT's two-letter code
STATIONS = {
    "Secaucus Upper Lvl": "SE",
    "Newark Penn Station": "NP",
    "Newark Broad Street": "ND",
    "Hoboken": "HB",
    "New York Penn Station": "NY",
}
OTHER_RAILROADS = ["AM", "SP"]  # line codes for Amtrak and SEPTA
API_TIME = "%d-%b-%Y %I:%M:%S %p"


class LiveError(Exception):
    """A problem to show the user in plain words, without request details."""


class TokenRejected(Exception):
    """The saved token has expired or is not valid."""


def call(method, **fields):
    """POST one form to the API and return the decoded answer. Errors never include the fields."""
    try:
        answer = requests.post(API + method, files={k: (None, v) for k, v in fields.items()}, timeout=30)
    except requests.RequestException:
        raise LiveError("Could not reach NJ TRANSIT's server. Check the internet connection and try again.") from None
    try:
        body = answer.json()
    except ValueError:
        body = None
    message = str(body.get("errorMessage") or "").lower() if isinstance(body, dict) else ""
    if "limit" in message or answer.status_code == 429:
        raise LiveError("NJ TRANSIT's daily limit for this call has been reached. Try again tomorrow.")
    if "token" in message or (method != "getToken" and answer.status_code == 401):
        raise TokenRejected
    if message or not answer.ok or body is None:
        if method == "getToken":
            raise LiveError("Login failed. Check NJT_USERNAME and NJT_PASSWORD, and that the account is approved for RailData.")
        raise LiveError(f"NJ TRANSIT's server could not answer {method} (status {answer.status_code}). Try again later.")
    return body


def read_token_file():
    try:
        return json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def new_token():
    """Log in, save the token and return it. Stops before using up the daily allowance."""
    today = f"{datetime.now(EASTERN):%Y-%m-%d}"
    saved = read_token_file()
    used = saved.get("logins", 0) if saved.get("day") == today else 0
    if used >= MAX_NEW_TOKENS_PER_DAY:
        raise LiveError(f"Already logged in {used} times today. Stopping to stay under NJ TRANSIT's daily limit.")

    # Environment variables first, then .env
    saved_env = dotenv_values(ROOT / ".env")
    username, password = (os.environ.get(name) or saved_env.get(name) for name in ("NJT_USERNAME", "NJT_PASSWORD"))
    if not username or not password:
        raise LiveError("NJT_USERNAME or NJT_PASSWORD was not found in the environment or in .env.")
    # Count the login before making it, so failed ones count too
    TOKEN_FILE.write_text(json.dumps({"day": today, "logins": used + 1}), encoding="utf-8")
    try:
        answer = call("getToken", username=username, password=password)
    except TokenRejected:
        answer = {}
    if str(answer.get("Authenticated")).lower() != "true" or not answer.get("UserToken"):
        raise LiveError("Login failed. Check NJT_USERNAME and NJT_PASSWORD, and that the account is approved for RailData.")
    TOKEN_FILE.write_text(json.dumps({"day": today, "logins": used + 1, "token": answer["UserToken"]}), encoding="utf-8")
    return answer["UserToken"]


def fetch_boards():
    """Return {station: answer} for every station, logging in again once if the token has expired."""
    token = read_token_file().get("token")
    fresh = token is None
    if fresh:
        token = new_token()
    boards = {}
    for station, code in STATIONS.items():
        try:
            boards[station] = call("getTrainSchedule", token=token, station=code)
        except TokenRejected:
            if fresh:
                raise LiveError("NJ TRANSIT rejected a new login token. Check that the account is approved for RailData.") from None
            token, fresh = new_token(), True
            try:
                boards[station] = call("getTrainSchedule", token=token, station=code)
            except TokenRejected:
                raise LiveError("NJ TRANSIT rejected a new login token. Check that the account is approved for RailData.") from None
    return boards


def delay_minutes(seconds_late, status):
    """Minutes late, never below 0 (the 2018-2019 data also counts early trains as 0).

    Uses the API's seconds late, or text such as "5 min late" if that is blank.
    """
    try:
        return round(max(0.0, float(seconds_late)) / 60, 1)
    except (TypeError, ValueError):
        pass
    late = re.search(r"(\d+)\s*min\w*\s+late", str(status), re.IGNORECASE)
    if late:
        return float(late.group(1))
    return 0.0 if re.search(r"on\s*time", str(status), re.IGNORECASE) else None


def board_rows(boards, pulled_at):
    """One row per NJ TRANSIT train on each board. Returns (rows, names that did not match)."""
    known_lines = {**LINE_NAMES, **{name: name for name in LINE_NAMES.values()}}
    rows, unmatched = [], set()
    for station, board in boards.items():
        if str(board.get("STATION_2CHAR") or "").strip() != STATIONS[station]:
            unmatched.add(f"station: asked for {station}, got {board.get('STATIONNAME')!r}")
            continue
        for train in board.get("ITEMS") or []:
            train_id = str(train.get("TRAIN_ID") or "").strip()
            if str(train.get("LINECODE") or "").strip() in OTHER_RAILROADS:
                continue
            line_raw = str(train.get("LINE") or "").strip()
            if line_raw not in known_lines:
                unmatched.add(f"line: {line_raw!r}")
            if not train_id.isdigit():
                unmatched.add(f"train id: {train_id!r}")
                continue
            status = str(train.get("STATUS") or "").strip()
            cancelled = "cancel" in status.lower()
            rows.append({
                "pulled_at": f"{pulled_at:%Y-%m-%d %H:%M:%S}",
                "station": station,
                "train_id": train_id,
                "line": known_lines.get(line_raw),
                "line_raw": line_raw,
                # Same rule as the historical data: odd train numbers run outbound
                "direction": OUTBOUND if int(train_id) % 2 else INBOUND,
                "scheduled_time": datetime.strptime(train["SCHED_DEP_DATE"], API_TIME),
                "delay_minutes": None if cancelled else delay_minutes(train.get("SEC_LATE"), status),
                "status": status,
                "is_cancelled": cancelled,
                # 0 = the train starts here, 1 = it is passing through, 2 = it ends here
                "station_position": str(train.get("STATION_POSITION") or "").strip(),
                # Trains that have not left their first stop show 0 minutes late, which is not a reading
                "under_way": any(str(stop.get("DEPARTED")).upper() == "YES" for stop in train.get("STOPS") or []),
                "seconds_late": str(train.get("SEC_LATE") or "").strip(),
                "gps_time": str(train.get("GPSTIME") or "").strip(),
                "last_modified": str(train.get("LAST_MODIFIED") or "").strip(),
            })
    return pd.DataFrame(rows), sorted(unmatched)


def check_station_names():
    """Station names here that do not exist in data-processed (skipped where there is no such folder)."""
    if not (PROCESSED_DIR / "clean.csv").exists():
        return []
    used = pd.read_csv(PROCESSED_DIR / "clean.csv", usecols=["to"])["to"].unique()
    return [f"station: {name!r}" for name in STATIONS if name not in used]


def main():
    pulled_at = datetime.now(EASTERN)
    rows, unmatched = board_rows(fetch_boards(), pulled_at)
    if rows.empty:
        raise LiveError("The boards came back without any NJ TRANSIT trains, so nothing was saved.")
    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    out_path = LIVE_DIR / f"{pulled_at:%Y-%m-%d_%H%M%S}.csv"
    rows.to_csv(out_path, index=False)

    print(f"Pulled {pulled_at:%A, %B %d, %Y at %I:%M %p} Eastern: {len(rows)} NJ TRANSIT trains")
    print(rows.groupby("station", sort=False).agg(
        trains=("train_id", "size"), under_way=("under_way", "sum"),
        cancelled=("is_cancelled", "sum")).to_string())
    names = check_station_names() + unmatched
    print("\nNames that do not match the historical data:", "; ".join(names) if names else "none")
    print(f"Saved {out_path.relative_to(ROOT)}")


if __name__ == "__main__":
    try:
        main()
    except LiveError as problem:
        sys.exit(f"Live data pull stopped: {problem}")
