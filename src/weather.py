"""Load daily Newark Airport weather (NOAA) and join it to the train data by date.

Run from the command line to check the weather days:
    python src/weather.py

Or reuse in code (tag_events.py does this when it builds tagged.csv):
    from weather import add_weather, load_weather
    df = add_weather(df, load_weather())

Units are inches, degrees Fahrenheit and miles per hour. Weather is one value per
calendar day at one airport, so it cannot say what hour it rained or what
conditions were like far out on a line.
"""

from pathlib import Path

import pandas as pd

from settings import RAW_DIR

WEATHER_PATTERN = "weather_newark_*.csv"  # one or more NOAA files

MEASURES = ["PRCP", "SNOW", "SNWD", "TMAX", "TMIN", "AWND"]

# NOAA weather types. They mark that something was seen that day, not how much.
WEATHER_TYPES = {
    "WT01": "wt_fog",
    "WT02": "wt_heavy_fog",
    "WT03": "wt_thunder",
    "WT04": "wt_sleet",
    "WT05": "wt_hail",
    "WT06": "wt_ice",
    "WT08": "wt_haze",
    "WT09": "wt_blowing_snow",
}

RAIN_INCHES = 0.1
HEAVY_RAIN_INCHES = 0.5
SNOW_INCHES = 0.1  # smallest amount NOAA records
HEAT_DEGREES = 90


def load_weather(raw_dir=RAW_DIR):
    """Return one row per date with the measures, weather types and simple flags.

    rain_day      0.1+ inch of precipitation (includes melted snow)
    heavy_rain    0.5+ inch; these days are also rain_day
    snow_day      0.1+ inch of new snow
    extreme_heat  high of 90 F or more
    """
    paths = sorted(Path(raw_dir).glob(WEATHER_PATTERN))
    if not paths:
        raise FileNotFoundError(f"No weather file ({WEATHER_PATTERN}) found in {raw_dir}")
    raw = pd.concat([pd.read_csv(path, parse_dates=["DATE"]) for path in paths], ignore_index=True)
    if raw["DATE"].duplicated().any():
        raise ValueError("The weather data has more than one row for a date")

    weather = raw[["DATE"] + MEASURES].rename(columns={"DATE": "date"})
    for code, name in WEATHER_TYPES.items():
        weather[name] = raw[code].eq(1)  # blank means not observed
    weather["rain_day"] = weather["PRCP"] >= RAIN_INCHES
    weather["heavy_rain"] = weather["PRCP"] >= HEAVY_RAIN_INCHES
    weather["snow_day"] = weather["SNOW"] >= SNOW_INCHES
    weather["extreme_heat"] = weather["TMAX"] >= HEAT_DEGREES
    return weather


def add_weather(df, weather):
    """Return df with the weather columns joined by date. No rows are added or dropped."""
    missing = sorted(set(df["date"]) - set(weather["date"]))
    if missing:
        raise ValueError(f"No weather for {len(missing)} dates, starting with {missing[0]:%Y-%m-%d}")
    return df.merge(weather, on="date", how="left", validate="many_to_one")


def weather_group(df):
    """Put each row in exactly one group: snow, heavy rain, rain, extreme heat or normal.

    Snow comes first because melted snow also counts as precipitation. `rain` is
    0.1 to 0.49 inch.
    """
    group = pd.Series("normal", index=df.index)
    group[df["extreme_heat"]] = "extreme heat"
    group[df["rain_day"]] = "rain"
    group[df["heavy_rain"]] = "heavy rain"
    group[df["snow_day"]] = "snow"
    return group.rename("weather")


def main(raw_dir=RAW_DIR):
    weather = load_weather(raw_dir)
    study = weather[weather["date"].dt.month >= 8]  # the train data covers August to December
    print(f"{len(weather)} days loaded, {len(study)} in August to December")
    print("\nDays with each flag:")
    print(study[["rain_day", "heavy_rain", "snow_day", "extreme_heat"]].sum().to_string())
    print("\nDays in each group:")
    print(weather_group(study).value_counts().to_string())


if __name__ == "__main__":
    main()
