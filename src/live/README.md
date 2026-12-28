# Live data check

Takes one snapshot of NJ TRANSIT's live departure boards and compares it with the 2018–2019 risk scores.

```
python src/live/fetch_live.py     # 5 calls: saves data-raw/live/<timestamp>.csv
python src/live/score_live.py     # no calls: saves data-processed/live_snapshot.csv and .json
python src/build_dashboard.py     # no calls: puts the saved snapshot on the dashboard
```

`score_live.py` needs `data-processed/risk_scores_by_direction.csv`, which `python src/risk_model.py` creates.

## Credentials

Request access at the [developer portal](https://developer.njtransit.com/registration/), then create a file called `.env` in the project folder:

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

To stay well inside these, the token is saved and reused until NJ TRANSIT rejects it, the script stops itself after 3 logins in a day, and it avoids `isValidToken` and `getStationSchedule`, which are reported to have very low limits.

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
