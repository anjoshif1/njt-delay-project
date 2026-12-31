"""Save the few risk scores the live check needs to live/risk_lookup.csv, which is on GitHub.

    python src/live/export_lookup.py      after python src/risk_model.py

The daily GitHub run has no data-processed folder, so score_live.py uses this file there.
"""

import pandas as pd

from fetch_live import STATIONS
from score_live import BENCHMARK, LOOKUP, SCORES


def main():
    scores = pd.read_csv(SCORES)
    lookup = scores.loc[scores["station"].isin(STATIONS), BENCHMARK + ["predicted_pct_late", "risk"]]
    LOOKUP.parent.mkdir(exist_ok=True)
    lookup.rename(columns={"risk": "risk_level"}).to_csv(LOOKUP, index=False, lineterminator="\n")
    print(f"Saved {len(lookup)} scores for {lookup['station'].nunique()} stations to {LOOKUP}")


if __name__ == "__main__":
    main()
