"""Keep live.json and live_history.csv going from one published site to the next.

    python src/live/site_data.py restore    copy both files from the published site into docs/
    python src/live/site_data.py plan       decide whether this run should pull live data
    python src/live/site_data.py update     put the newest snapshot into the files in docs/

Every snapshot goes into live.json. The history keeps only comparable weekday PM-peak pulls:
see keep_rush_hour. restore and update apply its rules to the whole file. Times are New York time.

Used by .github/workflows/live-check.yml. Each publish replaces the whole site, so the history
lives only there. If the old files cannot be read for any reason except not existing yet,
restore stops with an error, so that an empty history is never published over a full one.
"""

import io
import json
import os
import shutil
import sys
import time
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from baseline import PM_PEAK
from settings import HOLIDAYS, PROCESSED_DIR, ROOT

SITE = "https://anjoshif1.github.io/njt-delay-project/"
DOCS = ROOT / "docs"
SNAPSHOT = PROCESSED_DIR / "live_snapshot.json"
LIVE, HISTORY = "live.json", "live_history.csv"
KEY = ["date", "station"]

# One-time clean-up: the only pulls on this day were evening tests started by hand
TEST_DAY = "2026-12-30"


def check(name, content):
    """Raise an error if a file is not what it should be."""
    if name == LIVE:
        json.loads(content)["stations"]
    else:
        pd.read_csv(io.BytesIO(content))[KEY]


def download(name, tries=4, wait=10):
    """Return a published file, or None if it does not exist yet."""
    for attempt in range(tries):
        if attempt:
            time.sleep(wait)
        try:
            # The changing address avoids an old copy from the web cache
            answer = requests.get(f"{SITE}{name}?t={time.time_ns()}", timeout=30)
            if answer.status_code == 404:
                return None
            if answer.ok:
                check(name, answer.content)
                return answer.content
        except (requests.RequestException, ValueError, KeyError, TypeError):
            pass
    sys.exit(f"Could not read {name} from the published site. Stopping, so the site stays as it is.")


def restore():
    for name in (LIVE, HISTORY):
        content = download(name)
        if content is None:
            (DOCS / name).unlink(missing_ok=True)
            print(f"{name}: not on the site yet")
        else:
            (DOCS / name).write_bytes(content)
            print(f"{name}: restored")
    if (DOCS / HISTORY).exists():
        before = pd.read_csv(DOCS / HISTORY)
        after = keep_rush_hour(before)
        after.to_csv(DOCS / HISTORY, index=False, lineterminator="\n")
        print(f"{HISTORY}: {len(before) - len(after)} row(s) removed, {after['date'].nunique()} day(s) kept")


def run_type():
    """scheduled for GitHub's schedule and the outside timer, which sends trigger=timer. Otherwise manual."""
    event, trigger = os.environ.get("GITHUB_EVENT_NAME"), os.environ.get("TRIGGER")
    timer = event == "workflow_dispatch" and trigger == "timer"
    return "scheduled" if event == "schedule" or timer else "manual"


def why_not(day, clock, kind):
    """Why a pull does not belong in the history, or None if it does. clock is New York time, HH:MM."""
    if day == TEST_DAY:
        return "it was a test"
    if kind != "scheduled":
        return "it was started by hand"
    if not PM_PEAK[0] <= int(clock[:2]) <= PM_PEAK[1]:
        return f"{clock} is outside the PM peak, {PM_PEAK[0]}:00 to {PM_PEAK[1]}:59 New York time"
    if pd.Timestamp(day).day_of_week >= 5 or day in HOLIDAYS:
        return "trains run a weekend or holiday schedule"
    return None


def keep_rush_hour(history):
    """Drop pulls that do not belong, then keep only the first pull of each day."""
    if "run_type" not in history:  # files from before this column existed
        history = history.assign(run_type="manual")
    history = history[["date", "pulled_at", "run_type"] + [c for c in history if c not in ("date", "pulled_at", "run_type")]]
    good = [why_not(day, pulled[11:16], kind) is None
            for day, pulled, kind in zip(history["date"], history["pulled_at"], history["run_type"])]
    history = history[pd.Series(good, index=history.index, dtype=bool)]
    first = history.groupby("date")["pulled_at"].transform("min")
    return history[history["pulled_at"] == first].drop_duplicates(KEY).sort_values("date", kind="stable", ignore_index=True)


def add_day(history, snapshot, kind):
    """History with this snapshot added, if the rules allow it."""
    new = pd.DataFrame(snapshot["stations"])
    new.insert(0, "date", snapshot["pulled_at"][:10])
    new.insert(1, "pulled_at", snapshot["pulled_at"])
    new.insert(2, "run_type", kind)
    if history is not None:
        new = pd.concat([history.astype(object), new.astype(object)], ignore_index=True)
    return keep_rush_hour(new)


def why_skip(now, kind, history):
    """Why an automatic run should not log in to NJ TRANSIT, or None if it should. Manual runs always pull."""
    if kind == "manual":
        return None
    day = f"{now:%Y-%m-%d}"
    if history is not None and day in set(history["date"]):
        return "today is already in the history"
    return why_not(day, f"{now:%H:%M}", kind)


def plan():
    """Tell the workflow whether to pull. Run after restore, so the history is the published one."""
    path = DOCS / HISTORY
    reason = why_skip(pd.Timestamp.now("America/New_York"), run_type(), pd.read_csv(path) if path.exists() else None)
    print(f"::notice::No live pull: {reason}." if reason else "Pulling live data.")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write(f"pull={'false' if reason else 'true'}\n")


def update():
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    pulled_at, kind, path = snapshot["pulled_at"], run_type(), DOCS / HISTORY
    history = add_day(pd.read_csv(path) if path.exists() else None, snapshot, kind)
    history.to_csv(path, index=False, lineterminator="\n")
    shutil.copyfile(SNAPSHOT, DOCS / LIVE)
    print(f"{LIVE}: pulled {pulled_at} New York time, {kind} run")

    day = pulled_at[:10]
    reason = why_not(day, pulled_at[11:16], kind)
    if reason is None and pulled_at not in set(history["pulled_at"]):
        reason = "this day already has an earlier pull"
    if reason:
        # A scheduled run that is left out gets a warning on GitHub's run page
        print(f"{'::warning::' if kind == 'scheduled' else ''}Not added to the history: {reason}.")
    if day[:4] not in {holiday[:4] for holiday in HOLIDAYS}:
        print(f"::warning::No holidays listed for {day[:4]}. Add them to HOLIDAYS in src/settings.py.")
    print(f"{HISTORY}: {history['date'].nunique()} day(s)")


if __name__ == "__main__":
    steps = {"restore": restore, "plan": plan, "update": update}
    if len(sys.argv) != 2 or sys.argv[1] not in steps:
        sys.exit("Use: python src/live/site_data.py restore | plan | update")
    steps[sys.argv[1]]()
