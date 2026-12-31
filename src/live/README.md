# Live data check

Takes one snapshot of NJ TRANSIT's live departure boards and compares it with the 2018–2019 risk scores.

```
python src/live/fetch_live.py     # 5 calls: saves data-raw/live/<timestamp>.csv
python src/live/score_live.py     # no calls: saves data-processed/live_snapshot.csv and .json
python src/build_dashboard.py     # no calls: puts the saved snapshot on the dashboard
```

`score_live.py` uses `data-processed/risk_scores_by_direction.csv` (from `python src/risk_model.py`). Where that file is missing, as on GitHub, it uses `live/risk_lookup.csv`, a small copy with only the live stations. After rerunning the risk model, refresh the copy with `python src/live/export_lookup.py` and commit it.

## Daily update

`.github/workflows/live-check.yml` publishes the site in three cases:

| Trigger | Pulls live data? |
|---|---|
| Weekdays at 22:30 UTC (5:30 pm in New York in winter, 6:30 pm in summer; GitHub can start late) | Yes |
| Manual run from the Actions tab | Yes |
| Push to `main` | No: it republishes the page with the current live data, to save logins |

Each run does the following:

1. `site_data.py restore` downloads the current `live.json` and `live_history.csv` from the site. A missing file means a new history. Any other problem stops the run and leaves the site as it is, so the history is never overwritten by an empty one.
2. `fetch_live.py` and `score_live.py` take and score one snapshot. If this fails, the run shows a warning and publishes the previous files.
3. `site_data.py update` writes the new `live.json` and adds the day to `live_history.csv`. A second pull on the same day replaces the first.
4. The `docs/` folder is published with GitHub's Pages actions. Nothing is committed.

The history exists only on the published site and in each run's `github-pages` artifact, which GitHub keeps for up to 90 days. Switching Pages back to publishing from a branch would remove it from the site.

## Credentials

Request access at the [developer portal](https://developer.njtransit.com/registration/), then store the username and password in one of two places. The scripts look for environment variables first, then `.env`.

- **On GitHub:** repository secrets named `NJT_USERNAME` and `NJT_PASSWORD` (Settings → Secrets and variables → Actions). Only the pull step of the workflow receives them.
- **On your computer:** a file called `.env` in the project folder:

```
NJT_USERNAME=your username
NJT_PASSWORD=your password
```

`.env` and the saved token (`.njt_token.json`) are in `.gitignore`. Never commit either one. The published dashboard contains only station totals and never contacts NJ TRANSIT.

## Endpoints used

From the [RailData API v2 documentation](https://raildata.njtransit.com/swagger/index.html). Every call is a POST to `https://raildata.njtransit.com/api/TrainData/`.

| Endpoint | Sends | Used for | Calls per run |
|---|---|---|---|
| `getToken` | username, password | logging in | 0, or 1 when there is no working token |
| `getTrainSchedule` | token, station code | the next trains at one station (up to about 19), with seconds late and stops | 5, one per station |

The GTFS-RAIL feeds are not needed: the board already gives the schedule and the delay together.

## Limits

| Limit | Source |
|---|---|
| 100,000 requests a day without written consent | [Terms of use](https://developer.njtransit.com/terms/) |
| Commonly 40,000 requests a day per data API; the portal's Usage page shows your own | [Developer portal docs](https://developer.njtransit.com/registration/docs) |
| Fewer logins, with no number given; tokens last a number of hours and should be reused | Developer portal docs |
| About 5 to 10 a day for logins and a few other calls | Not official: notes in the open-source [raildata](https://pkg.go.dev/github.com/jtarrio/raildata) client |

To stay well inside these, the GitHub run logs in once per pull (one a day, plus any manual runs). On your own computer, the token is saved and reused until NJ TRANSIT rejects it, the script stops itself after 3 logins in a day, and it avoids `isValidToken` and `getStationSchedule`, which are reported to have very low limits.

The terms also require saying that data more than a minute old may not be real-time, and not implying that it is accurate or that NJ TRANSIT endorses the project.

## How trains are compared

- Amtrak and SEPTA trains are left out. Line names use the mapping in `src/clean.py`; names that do not match are listed, not guessed.
- Direction comes from the train number (odd is outbound), and early trains count as 0 minutes late, both as in the historical data.
- **Only trains already under way are compared.** A train that has not left its first stop usually shows 0 minutes late, which is a placeholder, not a reading.
- Each train is matched to the predicted late share for the same station, day type, hour and direction. The live and predicted shares cover the same trains.

## Limits of the comparison

- One pull covers a handful of trains, so one late train changes a station's share a lot. It is a demo, not a test of the model.
- Hoboken and New York Penn have no prediction: the historical data has only estimated arrival times there.
- On-time trains leave the board when they depart, while late ones stay on it, so a snapshot can make delays look more common.
- Lateness is measured now, wherever the train is, not when it reaches the station.
- Timetables have changed since 2019, and holiday weeks are not typical.
