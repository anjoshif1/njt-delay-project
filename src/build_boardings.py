"""Build data-processed/boardings.csv: average weekday rail boardings by station.

Run from the command line:
    python src/build_boardings.py

Source: data-raw/NJT_boarding_data_fy2019_2025.pdf, pages 2 and 3. The scan's text
layer is unusable (almost every number is missing), so the numbers below were read
from the page images. The PDF also prints % changes, which are used here to check
every number that can be checked. A passing check still allows an error of a few
riders (up to about 50 at New York Penn), because the printed % is rounded.

The PDF's 2025 column is the FIRST QUARTER of FY2025 (July to September 2024), not
the full year. Summer travel makes the shore stations look busier than usual.
"""

from io import StringIO
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CLEAN_PATH = ROOT / "data-processed" / "clean.csv"
OUT_PATH = ROOT / "data-processed" / "boardings.csv"

# Columns: name in the PDF, line in the PDF, FY2019, Q4 FY2024, Q1 FY2025,
# then the printed % change of Q1 FY2025 from Q4 FY2024 and from FY2019
READINGS = """
New York Penn,Terminal,94380,64105,62786,-2.1,-33.5
Newark Penn,Terminal,27807,15650,15755,0.7,-43.3
Hoboken,Terminal,17302,8308,8334,0.3,-51.8
Secaucus Jct,Terminal,29308,18638,18873,1.3,-35.6
Newark Airport,NEC,4691,4077,4172,2.3,-11.0
North Elizabeth,NEC,871,677,700,3.4,-19.7
Elizabeth,NEC,3500,2978,3047,2.3,-13.0
Linden,NEC,2374,1823,1825,0.1,-23.1
Rahway,NEC,3175,2184,2197,0.6,-30.8
Metropark,NEC,7347,3638,3590,-1.3,-51.1
Metuchen,NEC,3528,1868,1847,-1.1,-47.7
Edison,NEC,2773,1633,1624,-0.6,-41.5
New Brunswick,NEC,4457,3229,3255,0.8,-27.0
Jersey Ave,NEC,1416,617,558,-9.6,-60.6
Princeton Jct,NEC,6737,4213,3996,-5.1,-40.7
Princeton,NEC,451,568,431,-24.1,-45.2
Hamilton,NEC,5206,3405,3296,-3.2,-36.7
Trenton,NEC,3673,2593,2510,-3.2,-31.7
Avenel,Coast,271,266,256,-4.0,-5.7
Woodbridge,Coast,1668,998,988,-1.0,-40.8
Perth Amboy,Coast,723,556,540,-2.7,-25.3
South Amboy,Coast,1119,682,644,-5.5,-42.4
Aberdeen-Matawan,Coast,2272,1228,1151,-6.2,-49.3
Hazlet,Coast,832,568,541,-4.8,-35.0
Middletown,Coast,1200,669,620,-7.4,-48.3
Red Bank,Coast,981,669,644,-3.8,-34.3
Little Silver,Coast,697,401,376,-6.2,-46.0
Long Branch,Coast,1032,988,1101,11.5,6.8
Elberon,Coast,118,93,162,74.1,37.1
Allenhurst,Coast,134,108,155,43.9,16.0
Asbury Park,Coast,479,438,533,21.9,11.3
Bradley Beach,Coast,191,138,167,21.5,-12.5
Belmar,Coast,221,181,199,9.9,-10.1
Spring Lake,Coast,144,129,170,32.0,18.3
Manasquan,Coast,166,124,161,29.7,-2.8
Point Pleasant,Coast,233,207,251,20.9,7.7
Bay Head,Coast,175,150,227,51.1,29.8
Union,RVL,1433,971,1037,6.8,-27.6
Roselle Park,RVL,922,608,619,1.9,-32.8
Cranford,RVL,1432,754,722,-4.2,-49.5
Garwood,RVL,122,140,136,-2.9,11.6
Westfield,RVL,2567,1326,1293,-2.5,-49.6
Fanwood,RVL,1030,582,566,-2.9,-45.1
Netherwood,RVL,444,299,309,3.0,-30.6
Plainfield,RVL,697,583,590,1.2,-15.4
Dunellen,RVL,835,507,521,2.6,-37.7
Bound Brook,RVL,544,382,376,-1.5,-30.8
Bridgewater,RVL,310,209,212,1.1,-31.6
Somerville,RVL,683,444,430,-3.3,-37.0
Raritan,RVL,551,433,443,2.3,-19.5
North Branch,RVL,43,30,26,-12.3,-39.5
White House,RVL,83,55,52,-6.1,-37.5
Lebanon,RVL,20,13,15,19.7,-26.6
Annandale,RVL,63,70,69,-0.5,9.8
High Bridge,RVL,46,44,44,0.5,-4.3
Newark Broad St.,M&E,3085,2422,2528,4.4,-18.0
East Orange,M&E,502,447,432,-3.4,-14.0
Brick Church,M&E,2363,1862,1883,1.1,-20.3
Orange,M&E,1450,1383,1386,0.3,-4.4
Highland Avenue,M&E,272,226,227,0.7,-16.4
Mountain Station,M&E,332,207,184,-11.4,-44.6
South Orange,M&E,4150,2456,2361,-3.9,-43.1
Maplewood,M&E,3418,1812,1716,-5.3,-49.8
Millburn,M&E,1802,1205,1147,-4.8,-36.3
Short Hills,M&E,1646,1033,990,-4.2,-39.9
Summit,M&E,3736,2468,2359,-4.4,-36.9
Chatham,M&E,1528,919,894,-2.7,-41.5
Madison,M&E,1530,894,847,-5.3,-44.7
Convent,M&E,976,540,505,-6.5,-48.3
Morristown,M&E,1719,1169,1135,-2.9,-34.0
Morris Plains,M&E,628,428,411,-4.1,-34.6
Mount Tabor,M&E,23,11,11,-4.1,-53.6
Denville,M&E,479,308,308,0.0,-35.6
Dover,M&E,942,675,685,1.5,-27.3
New Providence,M&E,514,240,214,-10.9,-58.4
Murray Hill,M&E,551,270,257,-4.8,-53.3
Berkeley Heights,M&E,473,290,273,-5.8,-42.3
Gillette,M&E,137,79,72,-8.7,-47.2
Stirling,M&E,101,54,48,-10.9,-52.0
Millington,M&E,136,66,64,-2.3,-52.5
Lyons,M&E,375,204,192,-5.7,-48.7
Basking Ridge,M&E,97,55,53,-4.7,-45.4
Bernardsville,M&E,119,100,96,-4.5,-19.7
Far Hills,M&E,88,53,54,2.2,-38.4
Peapack,M&E,37,25,25,-1.7,-32.6
Gladstone,M&E,97,57,55,-2.8,-43.5
Watsessing,M-B,568,491,495,0.7,-12.8
Bloomfield,M-B,1640,1071,1074,0.2,-34.5
Glen Ridge,M-B,1412,771,762,-1.2,-46.1
Bay Street,M-B,1453,1127,1076,-4.6,-25.9
Walnut Street,M-B,1180,761,715,-6.0,-39.4
Watchung Avenue,M-B,820,584,549,-5.9,-33.0
Upper Montclair,M-B,582,474,452,-4.8,-22.5
Mountain Avenue,M-B,146,93,85,-8.6,-41.9
Montclair Heights,M-B,326,243,270,11.5,-17.1
Montclair State U.,M-B,593,254,294,15.6,-50.4
Little Falls,M-B,178,86,80,-7.2,-55.3
Wayne Route 23,M-B,129,52,52,-1.1,-60.1
Mountain View,M-B,132,35,36,0.8,-73.0
Lincoln Park,M-B,97,39,36,-6.9,-62.8
Towaco,M-B,102,51,50,-1.7,-50.6
Boonton,M-B,47,36,36,0.4,-23.3
Mountain Lakes,M-B,19,10,11,2.9,-45.2
Mount Arlington,M-B,106,53,56,4.1,-47.6
Lake Hopatcong,M-B,46,23,26,11.5,-44.2
Netcong,M-B,79,42,44,4.4,-44.3
Mount Olive,M-B,17,12,11,-6.1,-32.9
Hackettstown,M-B,87,57,58,1.3,-33.9
Rutherford,MLBC,1357,648,634,-2.2,-53.2
Wesmont,MLBC,436,271,261,-3.8,-40.1
Garfield,MLBC,166,103,99,-3.5,-40.3
Plauderville,MLBC,630,378,378,0.2,-39.9
Broadway,MLBC,323,193,199,3.3,-38.3
Radburn,MLBC,1606,825,819,-0.7,-49.0
Glen Rock,MLBC,1223,636,601,-5.5,-50.9
Kingsland,MLBC,587,312,311,-0.3,-47.0
Lyndhurst,MLBC,999,419,428,2.2,-57.2
Delawanna,MLBC,715,386,383,-0.6,-46.4
Passaic,MLBC,646,350,364,3.8,-43.7
Clifton,MLBC,926,513,517,0.9,-44.1
Paterson,MLBC,617,496,520,4.8,-15.8
Hawthorne,MLBC,535,357,363,1.6,-32.2
Ridgewood,MLBC,1732,1178,1155,-1.9,-33.3
Ho-Ho-Kus,MLBC,519,289,279,-3.4,-46.3
Waldwick,MLBC,499,300,297,-1.0,-40.4
Allendale,MLBC,389,261,266,2.1,-31.5
Ramsey Main St.,MLBC,533,343,338,-1.6,-36.6
Ramsey Route 17,MLBC,871,482,468,-2.9,-46.3
Mahwah,MLBC,156,103,115,11.5,-26.3
Suffern,MLBC,657,435,444,2.0,-32.4
Wood-Ridge,Pascack,301,140,136,-2.7,-54.7
Teterboro,Pascack,165,89,86,-3.1,-47.7
Essex Street,Pascack,361,199,192,-3.4,-46.8
Anderson Street,Pascack,463,235,227,-3.6,-51.0
New Bridge Landing,Pascack,570,340,336,-1.2,-41.1
River Edge,Pascack,592,272,275,1.0,-53.6
Oradell,Pascack,422,209,206,-1.4,-51.1
Emerson,Pascack,214,117,111,-5.1,-48.2
Westwood,Pascack,459,254,249,-1.9,-45.8
Hillsdale,Pascack,429,221,217,-1.8,-49.4
Woodcliff Lake,Pascack,118,76,77,1.7,-35.0
Park Ridge,Pascack,182,137,144,5.0,-21.3
Montvale,Pascack,170,113,115,1.6,-32.8
Philadelphia,ACL,220,456,565,23.8,20.2
Pennsauken,ACL,43,69,77,11.1,-19.5
Cherry Hill,ACL,48,91,105,14.8,-26.2
Lindenwold,ACL,171,172,193,12.1,-31.2
Atco,ACL,37,38,43,13.0,-36.0
Hammonton,ACL,52,66,73,11.1,-35.9
Egg Harbor,ACL,70,72,87,20.9,-32.7
Absecon,ACL,68,122,131,7.5,-24.2
Atlantic City,ACL,340,513,627,22.0,18.5
"""

LINES = {
    "Terminal": "Terminal (several lines)", "NEC": "Northeast Corridor",
    "Coast": "North Jersey Coast Line", "RVL": "Raritan Valley Line",
    "M&E": "Morris & Essex (Morristown and Gladstone)", "M-B": "Montclair-Boonton Line",
    "MLBC": "Main and Bergen County Lines", "Pascack": "Pascack Valley Line",
    "ACL": "Atlantic City Line",
}

# PDF name -> name in the rail data, where they differ
STATION_NAMES = {
    "New York Penn": "New York Penn Station", "Newark Penn": "Newark Penn Station",
    "Jersey Ave": "Jersey Avenue", "Princeton Jct": "Princeton Junction",
    "Middletown": "Middletown NJ", "Point Pleasant": "Point Pleasant Beach",
    "Newark Broad St.": "Newark Broad Street", "Convent": "Convent Station",
    "Watsessing": "Watsessing Avenue", "Montclair State U.": "Montclair State U",
    "Wayne Route 23": "Wayne-Route 23", "Broadway": "Broadway Fair Lawn",
    "Radburn": "Radburn Fair Lawn", "Ramsey Main St.": "Ramsey Main St",
    "Wood-Ridge": "Wood Ridge",
}

# One PDF row that covers two stations in the rail data. Boardings cannot be split.
COMBINED = {
    "Secaucus Jct": ["Secaucus Upper Lvl", "Secaucus Lower Lvl"],
    "Glen Rock": ["Glen Rock Main Line", "Glen Rock Boro Hall"],
}

# For these the PDF's last column compares with FY2018, so it cannot check FY2019
COMPARED_WITH_FY2018 = ["Princeton"]

# Blurry cells worth a look in the PDF
NOTES = {
    "Woodbridge": "FY2019 1,668 confirmed by owner against the PDF",
    "Madison": "FY2019 confirmed 1,530 by owner (printed change -44.7%)",
    "Wood-Ridge": "FY2019 301 confirmed by owner against the PDF",
    "Upper Montclair": "Q1 FY2025 452 confirmed by owner against the PDF",
}


def pct_fits(new, old, printed):
    """True if the printed % change is possible, given that all numbers are rounded."""
    low = ((new - 0.5) / (old + 0.5) - 1) * 100 - 0.05
    high = ((new + 0.5) / (old - 0.5) - 1) * 100 + 0.05
    return (low <= printed) & (printed <= high)


def build_boardings():
    df = pd.read_csv(StringIO(READINGS), names=[
        "pdf_station", "pdf_line", "fy2019", "q4_fy2024", "q1_fy2025", "pct_q4", "pct_fy2019"])
    if df["pdf_station"].duplicated().any():
        raise ValueError("A station appears twice")
    df["line"] = df["pdf_line"].map(LINES)
    df["station"] = df["pdf_station"].replace(STATION_NAMES)
    df["rail_data_stations"] = df["pdf_station"].map(COMBINED).str.join("; ").fillna(df["station"])

    df["note"] = df["pdf_station"].map(NOTES).fillna("")

    has_check = ~(df["pdf_line"].eq("ACL") | df["pdf_station"].isin(COMPARED_WITH_FY2018))
    df["fy2019_check"] = "not checkable"
    fits = pct_fits(df["q1_fy2025"], df["fy2019"], df["pct_fy2019"])
    df.loc[has_check, "fy2019_check"] = fits[has_check].map({True: "ok", False: "CHECK"})
    fits = pct_fits(df["q1_fy2025"], df["q4_fy2024"], df["pct_q4"])
    df["fy2025_check"] = fits.map({True: "ok", False: "CHECK"})
    return df


def main():
    df = build_boardings()
    rail = set(pd.read_csv(CLEAN_PATH, usecols=["to"])["to"].unique())

    print(f"{len(df)} stations")
    print("\nNames changed to match the rail data:")
    for pdf_name, name in STATION_NAMES.items():
        print(f"  {pdf_name} -> {name}")
    print("\nOne PDF row for two stations in the rail data:")
    for pdf_name, names in COMBINED.items():
        print(f"  {pdf_name} -> {' + '.join(names)}")

    named = df["rail_data_stations"].str.split("; ")
    print("\nIn the PDF but not in our rail data:")
    print("  " + ", ".join(df.loc[~named.map(lambda n: set(n) <= rail), "station"]))
    print("In our rail data but not in the PDF:")
    print("  " + ", ".join(sorted(rail - set(named.explode()))))

    print("\nChecks against the printed % changes:")
    print(pd.crosstab(df["fy2019_check"], df["fy2025_check"]).to_string())
    problems = df[(df["fy2019_check"] == "CHECK") | (df["fy2025_check"] == "CHECK")]
    print("\nNumbers that do not fit the printed % change:")
    print(problems.drop(columns=["line", "station", "rail_data_stations", "note"]).to_string(index=False)
          if len(problems) else "  none")

    print("\nBlurry cells to look at:")
    for name, note in NOTES.items():
        print(f"  {name}: {note}")

    out = df.rename(columns={"fy2019": "fy2019_weekday_boardings",
                             "q1_fy2025": "fy2025_q1_weekday_boardings"})
    out = out[["station", "line", "fy2019_weekday_boardings", "fy2025_q1_weekday_boardings",
               "pdf_station", "rail_data_stations", "fy2019_check", "fy2025_check", "note"]]
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_PATH, index=False)
    print(f"\nSaved {len(out)} stations to {OUT_PATH}")


if __name__ == "__main__":
    main()
