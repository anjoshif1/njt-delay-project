# Live data check

Takes one snapshot of NJ TRANSIT's live departure boards and compares it with the 2018–2019 risk scores.

```
python src/live/fetch_live.py     # 5 calls: saves data-raw/live/<timestamp>.csv
python src/live/score_live.py     # no calls: saves data-processed/live_snapshot.csv and .json
python src/build_dashboard.py     # no calls: puts the saved snapshot on the dashboard
```

`score_live.py` uses `data-processed/risk_scores_by_direction.csv` (from `python src/risk_model.py`). Where that file is missing, as on GitHub, it uses `live/risk_lookup.csv`, a small copy with only the live stations. After rerunning the risk model, refresh the copy with `python src/live/export_lookup.py` and commit it.

## Daily update

`.github/workflows/live-check.yml` publishes the site in four cases:

| Trigger | `run_type` | Pulls live data? |
|---|---|---|
| Outside timer, weekdays at 5:15 and 5:45 pm New York time ([setup](#set-up-the-outside-timer)) | `scheduled` | If needed |
| GitHub's schedule, five times each weekday, as a backup | `scheduled` | If needed |
| Manual run from the Actions tab | `manual` | Yes |
| Push to `main` | none | No |

"If needed" means it is the PM peak of a normal weekday and today is not in the history yet. Otherwise the run skips the NJ TRANSIT login and only republishes the site with its current live data. If the 5:15 pull fails, the 5:45 run tries again.

GitHub's schedule is only a backup because it can start hours late. Its times are in UTC, so they fall between 4:07 and 6:47 pm in New York in winter and between 5:07 and 7:47 pm in summer. On a day when GitHub is on time in winter, its 4:07 pm run makes the day's pull and the timer finds it done.

### What goes into the history

Every pull updates `live.json`, the latest snapshot. `live_history.csv` is kept as a like-for-like weekday PM-peak record, so a pull is added only if all of these are true:

- the run was started by the timer or the schedule, not by hand
- the pull was in the PM peak, 4:00 to 6:59 pm New York time. This is `PM_PEAK` in `src/baseline.py`, the same hours as in the 2018–2019 analysis
- trains were on a normal weekday schedule: no weekends, and no dates in `HOLIDAYS` in `src/settings.py`
- it is the first such pull of the day

A run that skips its pull says why on its page in the Actions tab. The rules are in `keep_rush_hour` in `site_data.py` and are applied to the whole file on every run, including pushes, so a pull that breaks them is also removed later. `TEST_DAY` removes the test pulls of December 30, 2026.

`run_type` is `scheduled` or `manual` (every row kept is `scheduled`), and `pulled_at` is New York time.

**Each December, add the next year's dates to `HOLIDAYS`** from [NJ TRANSIT's holiday list](https://www.njtransit.com/holidayservice), including the weekday on which a weekend holiday is observed. A run warns if the year has no dates. Days with a modified weekday schedule, such as Christmas Eve and New Year's Eve, are not on that list and are kept.

### Steps

Each run does the following:

1. `site_data.py restore` downloads the current `live.json` and `live_history.csv` from the site. A missing file means a new history. Any other problem stops the run and leaves the site as it is, so a failed download never wipes the history.
2. `site_data.py plan` decides whether to pull, using the rules above and the history just downloaded.
3. If so, `fetch_live.py` and `score_live.py` take and score one snapshot. If this fails, the run shows a warning and publishes the previous files.
4. `site_data.py update` writes the new `live.json` and, if the rules above allow it, adds the day to `live_history.csv`.
5. The `docs/` folder is published with GitHub's Pages actions. If that fails, the run waits 60 seconds and tries once more. Nothing is committed.

The history exists only on the published site and in each run's `github-pages` artifact, which GitHub keeps for up to 90 days. Switching Pages back to publishing from a branch would remove it from the site.

## Set up the outside timer

[cron-job.org](https://cron-job.org) is a free service that calls a web address at set times. Here it asks GitHub to start the workflow.

### 1. Create a GitHub token

The token lets the timer start the workflow. On GitHub:

1. Open your profile picture → **Settings** → **Developer settings** → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**.
2. Give it a name, such as `live-check-timer`, and an expiration date. Put the date in your calendar: the timer stops working when the token expires.
3. **Resource owner:** your own account.
4. **Repository access:** **Only select repositories**, then choose `njt-delay-project`.
5. **Permissions → Repository permissions → Actions: Read and write.** GitHub adds read-only **Metadata** itself. Leave everything else at no access.
6. Click **Generate token** and copy it. GitHub shows it only once.

This token can start, cancel and re-run workflows in this one repository. It cannot change code or read the repository secrets. **Paste it only into cron-job.org. Never put it in this repository.** If it leaks, delete it on the same GitHub page and make a new one.

### 2. Create the cron job

| Setting | Value |
|---|---|
| URL | `https://api.github.com/repos/anjoshif1/njt-delay-project/actions/workflows/live-check.yml/dispatches` |
| Schedule | Custom: Monday to Friday, hour 17, minutes 15 and 45 |
| Time zone | `America/New_York`, so daylight saving time is handled |
| Request method | `POST` |
| Notifications | On when the job fails, so an expired token is noticed |

Headers:

| Name | Value |
|---|---|
| `Accept` | `application/vnd.github+json` |
| `Authorization` | `Bearer YOUR_TOKEN` |
| `X-GitHub-Api-Version` | `2026-03-10` |
| `Content-Type` | `application/json` |

Request body:

```json
{"ref": "main", "inputs": {"trigger": "timer"}}
```

### 3. Test it

Use cron-job.org's test run. GitHub should answer **200**, and a new "Live check" run should appear in the Actions tab. Outside the PM peak, that run skips the NJ TRANSIT login and only republishes the site, so testing then is safe.

| Answer | Likely cause |
|---|---|
| 401 | The token is wrong or expired, or `Bearer ` is missing |
| 403 or 404 | The token does not cover this repository, lacks Actions: Read and write, or the URL has a typo |
| 422 | The body is wrong: check `ref` and `trigger` |

The request format is from GitHub's [workflow dispatch documentation](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event).

GitHub turns off the backup schedule after 60 days without activity in a public repository. If that happens, turn it back on in the Actions tab.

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

To stay well inside these, the GitHub run logs in once per pull (normally one a day, plus any manual runs). On your own computer, the token is saved and reused until NJ TRANSIT rejects it, the script stops itself after 3 logins in a day, and it avoids `isValidToken` and `getStationSchedule`, which are reported to have very low limits.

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
