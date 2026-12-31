# Power BI tables

These CSVs hold the same numbers as the web dashboard (`dashboard/index.html`). Both are rebuilt by
`python src/build_dashboard.py`, so do not edit the files by hand.

- Data covers August to December 2018 and 2019, without seven days when many trains are missing from the source (October 31
  and December 26 to 31, 2018). That leaves 299 days and 39 of the 40 games. **Late** means 6 or more minutes behind schedule.
- Numbers are plain. Columns with `pct` are percentages from 0 to 100, so 22.6 means 22.6%. `min` is minutes and `usd` is dollars.
- Set columns ending in `_order` as the "Sort by column" for the matching text column.

## Tables

| File | One row is | Chart it feeds |
|---|---|---|
| `headline_numbers.csv` | one number, with its unit | Headline cards (page 1) |
| `line_summary.csv` | a line and period (all day, AM peak, PM peak) | Late share by line (page 1) |
| `station_hour_risk.csv` | a station, day type and hour | Risk heatmap (page 1) |
| `delay_starting_points.csv` | a station, line and direction | Where delays start (page 1) |
| `cost_by_line.csv` | a line | Cost of delay by line (page 1) |
| `game_day_forecast.csv` | a line, station, game type and window | Expected late share on a game day (page 2) |
| `event_effects.csv` | a line, game type and window | Event effect table (page 2) |
| `pascack_monday_trains.csv` | a train, night and stop | Pascack Valley Monday nights (page 2) |
| `event_cost.csv` | one weeknight game, one weekend game or one season | Extra cost of games (page 2) |
| `lines.csv` | a line | Line filter (links tables) |
| `stations.csv` | a station on a line | Station filter (links tables) |

## How to link them

A station can be on several lines, so `station` repeats in `stations.csv`. The column `station_line_key` is unique there.

| From | To | Column | Type |
|---|---|---|---|
| `lines` | `stations`, `line_summary`, `cost_by_line`, `event_effects`, `game_day_forecast` | `line` | one to many |
| `stations` | `delay_starting_points` | `station_line_key` | one to many |
| `stations` | `station_hour_risk` | `station` | many to many, single direction: `stations` filters `station_hour_risk` |

- `cost_by_line` has one row per line, so Power BI may suggest one to one. That works too.
- Do not also link `lines` to `delay_starting_points`. The line filter already reaches it through `stations`.
- `headline_numbers`, `event_cost` and `pascack_monday_trains` need no links.

## Watch out for

- **Do not sum or average percentages** across rows. The exception is `pct_of_all_delay_starts`, which can be summed.
- **`game_day_forecast`:** rows with `is_whole_line` = True cover all stations on a line. Filter to either those rows or
  single stations, not both. Always show the range columns and the `label` text, "expected for a typical game".
- **`event_effects` and `event_cost`** hold two versions, in `games_included`: "All games" and "Without mixed-cause days"
  (leaves out Nov 4, 2019). Always filter to one.
- **`event_effects`:** `evidence` is "clear" when the 95% range excludes zero and the effect is at least 1 minute, in either
  direction. "Hint" excludes zero but is smaller, and "unclear" includes zero. The window "Earlier that day" is only a
  noise check and is not on the web page.
- **`station_hour_risk`:** the score covers all lines at a station together. Levels are low (under 15% late), medium (15 to
  30%) and high (30% or more). Terminals are missing because arrival times there are only estimates.
- **`cost_by_line`:** the lines add up to about $136 million. The figure to quote is about $130 million, range $90 to $140
  million (`headline_numbers`), because most other assumptions give a lower total.
- **`pascack_monday_trains`:** stops with only estimated times are left out, so some nights have fewer stops.
