"""Rebuild the dashboard: dashboard/index.html, its copy in docs/ and the Power BI tables.

    python src/build_dashboard.py               rebuild the tables, then the page
    python src/build_dashboard.py --page-only   rebuild only the page, from the saved tables

The "Live check" section starts with the snapshot last saved by src/live/score_live.py. On the
published site the page then loads live.json and live_history.csv, which the daily GitHub run
(.github/workflows/live-check.yml) puts next to it. The page itself never contacts NJ TRANSIT.

The page is one file with Plotly and the data inside it, so it opens without the internet.
GitHub Pages serves the copy in docs/index.html.
Layout and charts are in src/dashboard_template.html. dashboard_tables.py makes the numbers
and lists the files it needs. Numbers in the captions come from the data, but some wording in
the template describes the 2018-2019 findings: reread it when using other data.
"""

import argparse
import json
import shutil
from pathlib import Path

import pandas as pd
from plotly.offline import get_plotlyjs

import dashboard_tables
from settings import PROCESSED_DIR, ROOT

TEMPLATE = Path(__file__).with_name("dashboard_template.html")
README = Path(__file__).with_name("powerbi_readme.md")


def load_tables(folder):
    """Read every saved table as {name: {columns, rows}}."""
    out = {}
    for path in sorted(Path(folder).glob("*.csv")):
        table = pd.read_csv(path)
        out[path.stem] = {"columns": list(table.columns), "rows": json.loads(table.to_json(orient="values"))}
    return out


def load_live(folder):
    """The saved live snapshot from src/live/score_live.py, or null if there is none."""
    path = Path(folder) / "live_snapshot.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def build_page(tables, live, out_path):
    page = TEMPLATE.read_text(encoding="utf-8")
    data = json.dumps(tables, separators=(",", ":")).replace("</", "<\\/")
    live = json.dumps(live, separators=(",", ":")).replace("</", "<\\/")
    for marker, content in [("/*__DATA__*/", data), ("/*__LIVE__*/", live), ("/*__PLOTLY__*/", get_plotlyjs())]:
        if page.count(marker) != 1:
            raise ValueError(f"{TEMPLATE.name} must contain {marker} once")
        page = page.replace(marker, content)
    out_path.parent.mkdir(exist_ok=True)
    out_path.write_text(page, encoding="utf-8", newline="\n")
    print(f"Saved {out_path} ({out_path.stat().st_size / 1e6:.1f} MB)")


def main():
    parser = argparse.ArgumentParser(description="Rebuild the dashboard from the pipeline outputs.")
    parser.add_argument("--data-dir", default=PROCESSED_DIR, help="folder with the pipeline outputs")
    parser.add_argument("--page-only", action="store_true", help="reuse the saved tables")
    args = parser.parse_args()

    tables_dir = Path(args.data_dir) / "powerbi"
    if not args.page_only:
        dashboard_tables.main(args.data_dir)
        shutil.copyfile(README, tables_dir / "README.md")
    page = ROOT / "dashboard" / "index.html"
    build_page(load_tables(tables_dir), load_live(args.data_dir), page)
    (ROOT / "docs").mkdir(exist_ok=True)
    shutil.copyfile(page, ROOT / "docs" / "index.html")
    print("Copied to docs/index.html for GitHub Pages")


if __name__ == "__main__":
    main()
