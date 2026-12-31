"""Keep live.json and live_history.csv going from one published site to the next.

    python src/live/site_data.py restore    copy both files from the published site into docs/
    python src/live/site_data.py update     put the newest snapshot into both files in docs/

Used by .github/workflows/live-check.yml. Each publish replaces the whole site, so the history
lives only there. If the old files cannot be read for any reason except not existing yet,
restore stops with an error, so that an empty history is never published over a full one.
"""

import io
import json
import shutil
import sys
import time
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from settings import PROCESSED_DIR, ROOT

SITE = "https://anjoshif1.github.io/njt-delay-project/"
DOCS = ROOT / "docs"
SNAPSHOT = PROCESSED_DIR / "live_snapshot.json"
LIVE, HISTORY = "live.json", "live_history.csv"
KEY = ["date", "station"]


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


def add_day(history, snapshot):
    """History with this snapshot added. A later pull on the same day replaces the earlier one."""
    new = pd.DataFrame(snapshot["stations"])
    new.insert(0, "date", snapshot["pulled_at"][:10])
    new.insert(1, "pulled_at", snapshot["pulled_at"])
    if history is None:
        return new
    both = pd.concat([history.astype(object), new.astype(object)], ignore_index=True)
    return both.drop_duplicates(KEY, keep="last").sort_values("date", kind="stable", ignore_index=True)


def update():
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    path = DOCS / HISTORY
    history = add_day(pd.read_csv(path) if path.exists() else None, snapshot)
    history.to_csv(path, index=False, lineterminator="\n")
    shutil.copyfile(SNAPSHOT, DOCS / LIVE)
    print(f"{LIVE}: pulled {snapshot['pulled_at']}\n{HISTORY}: {history['date'].nunique()} day(s)")


if __name__ == "__main__":
    steps = {"restore": restore, "update": update}
    if len(sys.argv) != 2 or sys.argv[1] not in steps:
        sys.exit("Use: python src/live/site_data.py restore | update")
    steps[sys.argv[1]]()
