# NJ TRANSIT Rail Delays and MetLife Stadium Game Days

Where and when do NJ TRANSIT trains run late, what does it cost riders, and how much worse is it on MetLife Stadium game days?

**[Interactive dashboard](https://anjoshif1.github.io/njt-delay-project/)** · Aneesh M Joshi, Rutgers Business School, December 2026

*Independent student project. Not affiliated with or endorsed by NJ TRANSIT.*

## Overview

An analysis of about 2.2 million train-stop records (August to December, 2018 and 2019) that produces:

- a delay risk score by station and hour (146 stations)
- an estimate of what delays cost riders each year
- a measure of how NFL games at MetLife Stadium affect regular commuter service, with a forecast for a typical game

The work is packaged as a reusable Python pipeline, so it can be rerun on newer data.

## Key findings

A stop counts as late at 6 or more minutes behind schedule, in line with NJ TRANSIT's on-time standard.

**Everyday delays**

| Finding | Result |
|---|---|
| Stops running late | 23% (average 4.3 minutes late) |
| Morning vs. evening rush | 18% vs. 25% of stops late |
| Where delays start | Secaucus Upper Level, Newark Broad Street and Newark Penn: 26% of all delay starts |
| Cost to weekday riders | About $130 million a year (range $90–140 million) |

**MetLife game days** (39 NFL home games; a 40th is left out because most of that day's train data is missing)

- Only the three lines that share track with the stadium shuttle (Main, Bergen County and Pascack Valley) are clearly slowed: trains run an average of 1.5 to 2 extra minutes late before weeknight games.
- On Pascack Valley, trains 1647 and 1636 averaged 11 and 14 minutes late after 2019 Monday night games, against 1 and 2 minutes on normal Mondays.
- The cost to regular riders is about $6,700 per weeknight game and $43,000 per season: a targeted operations issue rather than a budget one.

**Prediction**

Tested on November and December 2019, no model (logistic regression, random forest, gradient boosting) outperformed a simple historical average by station, hour, day type and direction across all stops. Gradient boosting did better within game windows, but the dashboard uses the historical average plus an average game effect because it is easier to explain. It describes a typical game and cannot tell which games will go badly.

## Approach

1. **Cleaning:** NJ TRANSIT trains only; standardized line names; cancelled, estimated and physically implausible records excluded from delay measures.
2. **Event tagging:** each game day split into pre-game, in-game and post-game windows, compared with normal days on the same weekday, hours and year. Holidays and other stadium events are excluded from the comparison days.
3. **Risk scoring:** late-stop probability by station, hour, direction and day type, with weather as a control (NOAA, Newark Airport).
4. **Cost of delay:** delay minutes × riders affected (NJ TRANSIT FY2019 boardings) × USDOT's value of travel time ($20.10 per hour, 2024 dollars).
5. **Validation:** models trained on August 2018 to October 2019 and tested on November to December 2019; five trains verified by hand against the raw records.

## Repository

```
src/          pipeline (run_pipeline.py runs cleaning, events, weather, tagging and risk scores)
notebooks/    analysis with saved results, numbered in order
dashboard/    interactive dashboard (single HTML file)
docs/         copy of the dashboard served by GitHub Pages
live/         small table of risk scores used by the live check
```

## Reproducing

Python 3.15; packages in `requirements.txt`. The raw data is not included in this repository (see Data sources) and is expected in `data-raw/`:

| Data | File names |
|---|---|
| Train performance | `2018_08.csv` … `2018_12.csv`, `2019_08.csv` … `2019_12.csv` |
| NFL schedules | `giants_2018_schedule.csv`, `giants_2019_schedule.csv`, `jets_2018_schedule.csv`, `jets_2019_schedule.csv` |
| Weather | `weather_newark_2018_2019.csv` |

```
python src/run_pipeline.py
python src/build_boardings.py
jupyter nbconvert --to notebook --execute --inplace notebooks/05_delay_spread.ipynb notebooks/07_cost_of_delay.ipynb notebooks/08_event_model.ipynb notebooks/10_event_cost.ipynb
python src/build_dashboard.py
```

To rerun on newer data, set the input folder, output folder and training cutoff in `src/settings.py`, or as command-line options for `run_pipeline.py`. The notebooks and dashboard also contain text about the 2018-2019 results that would need rewriting. Season-specific inputs (kickoff times, holidays, other stadium events) are listed at the top of `src/build_events.py` and `src/tag_events.py`.

### Live check (updated on weekdays)

The dashboard's "Live check" compares NJ TRANSIT's live departure boards with the 2018–2019 risk scores. A GitHub Actions workflow, [`live-check.yml`](.github/workflows/live-check.yml), updates it each weekday in the PM peak (4 to 7 pm New York time). An outside timer starts it at 5:15 pm, with a second try at 5:45 pm, and GitHub's own schedule is the backup because it can run hours late:

1. Pull one snapshot from the RailData API and score it against [`live/risk_lookup.csv`](live/risk_lookup.csv), a small table of predicted late shares.
2. Add the day to `live_history.csv`, which is kept on the published site. Only the first automatic pull in the PM peak of a normal weekday counts. Manual runs update the snapshot only. After five days the dashboard charts predicted against actual.
3. Publish `docs/` with the new `live.json` and `live_history.csv`. Nothing is committed to the repository.

If the pull fails, the site keeps its previous live data. Offline, the dashboard shows the snapshot saved when it was built.

**Credentials:** request [developer access](https://developer.njtransit.com/registration/), then add `NJT_USERNAME` and `NJT_PASSWORD` as repository secrets (Settings → Secrets and variables → Actions). For local runs, put them in a file called `.env` in the project folder, which is in `.gitignore`. Never put them anywhere else in the repository.

```
python src/live/fetch_live.py
python src/live/score_live.py
python src/build_dashboard.py
```

Endpoints, limits and method are in [`src/live/README.md`](src/live/README.md).

## Limitations

- Pre-COVID data covering August to December only; ridership and timetables have changed since.
- Public, scraped data rather than NJ TRANSIT's internal records.
- End-of-line arrivals are recorded as estimates and cannot be used.
- The late share counts every stop, so it is not comparable with NJ TRANSIT's published on-time performance, which scores each train at its final stop.
- Game effects are associations, not proof of cause; only 11 of the 39 games were on weeknights.
- November 4, 2019 coincided with a timetable change and network-wide delays; results are also reported without it.
- Only about 70% of Raritan Valley Line records are usable, so its results are less certain.
- Seven days are excluded because the public feed recorded only 40% to 66% of the usual number of trains: October 31, 2018 and December 26, 27, 28, 29, 30 and 31, 2018. This removes one game (Cowboys at Giants, December 30, 2018), leaving 39.
- The Atlantic City Line and Princeton Shuttle are excluded because of gaps in the 2018 data.

## Data sources

- Train performance: Pranav Badami, [NJ Transit + Amtrak (NEC) Rail Performance](https://www.kaggle.com/datasets/pranavbadami/nj-transit-amtrak-nec-performance), Kaggle
- NFL schedules: [Pro Football Reference](https://www.pro-football-reference.com/)
- Weather: NOAA National Centers for Environmental Information, Daily Summaries, Newark Liberty International Airport
- Station boardings: [NJ TRANSIT FY2019–2025 boardings report](https://archive.org/details/njt-boarding-data-q-1-2025-1) (public records release), Internet Archive
- Live check: NJ TRANSIT RailData API, [developer portal](https://developer.njtransit.com/)
- Riders by hour: NYMTC, *Hub Bound Travel Data Report 2019*
- Value of time: USDOT, *Benefit-Cost Analysis Guidance for Discretionary Grant Programs* (December 2025)
