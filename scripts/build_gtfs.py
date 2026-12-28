"""Build the GTFS feed for Armenia from the tables in data/.

BASA routes are loops, the others have two directions. Most stops and all passing times are estimates. See README.md.
"""
import argparse
import calendar
import csv
import io
import json
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import holidays

ROOT = Path(__file__).resolve().parents[1]
MONTHS = 3
AGENCIES = {
    "basa": ("BASA - Buses Armenia", "https://www.busesarmenia.com.co/"),
    "cooburquin": ("Cooburquin", "https://www.cooburquin.com/"),
    "tucm": ("TUCM", "https://tucm.com.co/rutas/"),
}
# Routes to other municipalities have fares of their own, which are not in the feed.
INTERMUNICIPAL = {"basa-24", "basa-25", "basa-33", "cooburquin-21", "cooburquin-30"}
NOTE = "Paraderos, frecuencia y horas de paso aproximados."
DAY_NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
SERVICES = {"weekday": (1, 1, 1, 1, 1, 0, 0), "saturday": (0, 0, 0, 0, 0, 1, 0), "sunday": (0, 0, 0, 0, 0, 0, 1)}


def read(name):
    with (ROOT / "data" / f"{name}.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def clock(seconds):
    s = int(seconds)
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}"


def text_color(color):
    if not color:
        return ""
    r, g, b = (int(color[i:i + 2], 16) for i in (0, 2, 4))
    return "000000" if 0.299 * r + 0.587 * g + 0.114 * b > 140 else "FFFFFF"


def end_date(start, months):
    year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
    return date(year, month + 1, min(start.day, calendar.monthrange(year, month + 1)[1])) - timedelta(days=1)


def add_fares(t, start, end, sundays, routes):
    """Fares v2: one flat fare per boarding, with a surcharge on Sundays and public holidays.

    A new decree starts on a date, so every fare gets its own calendar dates through a timeframe.
    """
    if INTERMUNICIPAL - set(routes):
        raise ValueError("Unknown intermunicipal route")
    t["networks"].append(dict(network_id="municipal", network_name="Transporte público colectivo de Armenia"))
    t["route_networks"] += [dict(network_id="municipal", route_id=rid) for rid in routes if rid not in INTERMUNICIPAL]
    tariffs = [(date.fromisoformat(r["valid_from"]), r) for r in read("fares")]
    if tariffs != sorted(tariffs, key=lambda x: x[0]) or tariffs[0][0] > start:
        raise ValueError("fares.csv must be sorted and cover the start date")
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    for i, (first, r) in enumerate(tariffs):
        until = tariffs[i + 1][0] if i + 1 < len(tariffs) else date.max
        for kind, name in (("ordinary", "Pasaje"), ("sunday_holiday", "Pasaje dominical o festivo")):
            dates = [d for d in days if first <= d < until and (d in sundays) == (kind == "sunday_holiday")]
            if not dates:
                continue
            fid = f"{kind}-{first.year}"
            t["calendar_dates"] += [dict(service_id=f"fare-{fid}", date=d.strftime("%Y%m%d"), exception_type=1) for d in dates]
            t["timeframes"].append(dict(timeframe_group_id=fid, start_time="00:00:00", end_time="24:00:00", service_id=f"fare-{fid}"))
            t["fare_products"].append(dict(fare_product_id=fid, fare_product_name=name, amount=f"{int(r[kind])}.00", currency="COP"))
            t["fare_leg_rules"].append(dict(network_id="municipal", from_timeframe_group_id=fid, fare_product_id=fid))


def build(start):
    end = end_date(start, MONTHS)
    code = lambda d: d.strftime("%Y%m%d")
    routes = {r["route_id"]: r for r in read("routes")}
    patterns, service = defaultdict(list), defaultdict(list)
    for r in read("patterns"):
        patterns[r["pattern_id"]].append(r)
    for r in read("service"):
        service[r["pattern_id"]].append(r)
    if set(service) != set(patterns) or {p[0]["route_id"] for p in patterns.values()} != set(routes):
        raise ValueError("Every route needs stops and service")

    t = defaultdict(list)
    for aid, (name, url) in AGENCIES.items():
        t["agency"].append(dict(agency_id=aid, agency_name=name, agency_url=url, agency_timezone="America/Bogota", agency_lang="es"))
    for rid, r in routes.items():
        t["routes"].append(dict(route_id=rid, agency_id=r["agency_id"], route_short_name=r["short_name"], route_long_name=r["name"],
                                route_desc=NOTE, route_type=3, route_color=r["color"], route_text_color=text_color(r["color"])))
    for r in read("stops"):
        t["stops"].append(dict(stop_id=r["stop_id"], stop_name=r["stop_name"], stop_lat=r["lat"], stop_lon=r["lon"]))
    for r in read("shapes"):
        t["shapes"].append(dict(shape_id=r["pattern_id"], shape_pt_lat=r["lat"], shape_pt_lon=r["lon"],
                                shape_pt_sequence=r["sequence"], shape_dist_traveled=r["shape_dist_traveled"]))
    for name, days in SERVICES.items():
        t["calendar"].append(dict(service_id=name, **dict(zip(DAY_NAMES, days)), start_date=code(start), end_date=code(end)))
    festivos = holidays.country_holidays("CO", years=range(start.year, end.year + 1))
    for day in sorted(festivos):
        if start <= day <= end and day.weekday() != 6:
            t["calendar_dates"].append(dict(service_id="saturday" if day.weekday() == 5 else "weekday", date=code(day), exception_type=2))
            t["calendar_dates"].append(dict(service_id="sunday", date=code(day), exception_type=1))
    span = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    add_fares(t, start, end, {d for d in span if d.weekday() == 6 or d in festivos}, routes)

    for pid, stops in patterns.items():
        rid, loop = stops[0]["route_id"], stops[0]["headsign"] != stops[-1]["headsign"]
        for r in service[pid]:
            trip = f"{pid}-{r['service_id']}"
            t["trips"].append(dict(route_id=rid, service_id=r["service_id"], trip_id=trip, trip_headsign=stops[0]["headsign"],
                                   direction_id=stops[0]["direction_id"], shape_id=pid))
            t["frequencies"].append(dict(trip_id=trip, start_time=r["start_time"], end_time=r["end_time"],
                                         headway_secs=r["headway_secs"], exact_times=0))
            for i, s in enumerate(stops, 1):
                time = clock(s["run_seconds"])
                # On a loop the headsign changes at the far end.
                t["stop_times"].append(dict(trip_id=trip, arrival_time=time, departure_time=time, stop_id=s["stop_id"], stop_sequence=i,
                                            stop_headsign=s["headsign"] if loop else "", shape_dist_traveled=s["shape_dist_traveled"],
                                            timepoint=0))
    t["feed_info"].append(dict(feed_publisher_name="ColombiaTransit", feed_publisher_url="https://colombiatransit.co", feed_lang="es",
                               feed_start_date=code(start), feed_end_date=code(end), feed_version=code(start),
                               feed_contact_url="https://github.com/ColombiaTransit/gtfs-armenia/issues"))
    t["attributions"] += [
        dict(attribution_id="osm", organization_name="OpenStreetMap contributors (ODbL)", is_producer=1,
             attribution_url="https://www.openstreetmap.org/copyright")]
    return t


def write(tables, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, rows in sorted(tables.items()):
            f = io.StringIO(newline="")
            fields = list(dict.fromkeys(k for r in rows for k in r))
            writer = csv.DictWriter(f, fieldnames=fields, restval="", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
            z.writestr(f"{name}.txt", f.getvalue())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, default=datetime.now(ZoneInfo("America/Bogota")).date())
    parser.add_argument("--output", type=Path, default=ROOT / "build/gtfs-armenia.zip")
    args = parser.parse_args()
    tables = build(args.start)
    write(tables, args.output)
    print(json.dumps({k: len(v) for k, v in tables.items()}))


if __name__ == "__main__":
    main()
