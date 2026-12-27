"""Offline audit of passenger-facing BASA JSON snapshots; emits aggregates only."""
import argparse
import collections
import csv
import datetime as dt
import io
import json
import re
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("America/Bogota")


def stamp(value):
    try:
        x = dt.datetime.fromisoformat(value)
        return x.replace(tzinfo=ZONE) if x.tzinfo is None else x
    except (TypeError, ValueError):
        return None


def route_id(row, static_ids):
    poly = str(row["polyPasa"])
    key = row["rutaPasa"]
    if re.fullmatch(r"[0-9]+", poly) and key == "RUTA_" + poly:
        candidate = "basa-" + poly
    elif key == "RUTA_EXPRESA":
        candidate = {"Expresa": "basa-expresa-simon-bolivar",
                     "Expresa Gib": "basa-expresa-gibraltar"}.get(poly)
    else:
        candidate = None
    return candidate if candidate in static_ids else None


def vehicle_stats(rows, capture):
    ages = []
    assigned = []
    routes = collections.Counter()
    for row in rows:
        t = stamp(row.get("fecha_gps"))
        age = (capture - t).total_seconds() if t else None
        if age is not None:
            ages.append(age)
        route = row.get("ruta")
        routes[route] += 1
        if route and route != "SIN RUTA":
            assigned.append((age, row))
    return {
        "records": len(rows),
        "distinct_movil": len({r.get("movil") for r in rows}),
        "distinct_source_vehicle_keys": len({r.get("placa") for r in rows}),
        "route_counts": dict(routes),
        "ignition_counts": dict(collections.Counter(r.get("ignicion") for r in rows)),
        "state_counts": dict(collections.Counter(str(r.get("estadoMovil")) for r in rows)),
        "parsed_timestamps": len(ages),
        "future_timestamps": sum(a < 0 for a in ages),
        "freshness_seconds": {str(n): sum(0 <= a <= n for a in ages)
                              for n in (90, 300, 900, 3600, 86400)},
        "assigned": len(assigned),
        "assigned_fresh_90s": sum(a is not None and 0 <= a <= 90 for a, _ in assigned),
        "assigned_ignition_on": sum(r.get("ignicion") == "ENCENDIDO" for _, r in assigned),
    }


def compare(first, second):
    # Source keys are used only transiently; never serialize them.
    def unique(rows):
        counts = collections.Counter(r.get("placa") for r in rows)
        return {r["placa"]: r for r in rows if r.get("placa") and counts[r["placa"]] == 1}
    a, b = unique(first), unique(second)
    pairs = [(a[k], b[k]) for k in a.keys() & b.keys()]
    def advanced(x, y):
        p, q = stamp(x.get("fecha_gps")), stamp(y.get("fecha_gps"))
        return p is not None and q is not None and q > p
    return {"matched_unique_keys": len(pairs),
            "timestamps_advanced": sum(advanced(x, y) for x, y in pairs),
            "coordinate_pairs_changed": sum((x.get("latitud"), x.get("longitud")) !=
                                            (y.get("latitud"), y.get("longitud")) for x, y in pairs)}


def audit(raw, first_at, repeat_at):
    def read(name):
        return json.loads((raw / name).read_text())
    first, repeat = read("vehicles.json"), read("vehicles-repeat.json")
    catalog, shapes = read("catalog.json"), read("routes.json")
    with zipfile.ZipFile(raw / "release.zip") as z:
        def table(name):
            return list(csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig")))
        routes, trips, frequencies = table("routes.txt"), table("trips.txt"), table("frequencies.txt")
        info = table("feed_info.txt")
    ids = {r["route_id"] for r in routes}
    groups = collections.Counter(str(r["ruta"]) for r in shapes)
    crosswalk = [{"label": r["ruta"], "vehicle_route_key": r["rutaPasa"],
                  "geometry_group": str(r["polyPasa"]),
                  "geometry_points": groups[str(r["polyPasa"])],
                  "gtfs_route_id": route_id(r, ids)} for r in catalog]
    aliases = collections.defaultdict(list)
    for r in crosswalk:
        if r["gtfs_route_id"]:
            aliases[r["vehicle_route_key"]].append(r["gtfs_route_id"])
    return {
        "capture_utc": first_at.isoformat(),
        "repeat_utc": repeat_at.isoformat(),
        "source_timestamp_zone_assumption": str(ZONE),
        "first": vehicle_stats(first, first_at),
        "repeat": vehicle_stats(repeat, repeat_at),
        "comparison": compare(first, repeat),
        "catalog_rows": len(catalog),
        "catalog_active_flags": sum(r["estado"] == "Activo" for r in catalog),
        "messages_enabled": sum(r["mensaje"] == "Si" for r in catalog),
        "messages_disabled_with_text": sum(r["mensaje"] != "Si" and bool((r["mensaje_txt"] or "").strip()) for r in catalog),
        "geometry_total_points": len(shapes),
        "geometry_group_counts": dict(groups),
        "crosswalk": crosswalk,
        "ambiguous_vehicle_routes": {k: v for k, v in aliases.items() if len(v) > 1},
        "static": {"feed_info": info, "routes": len(routes), "trips": len(trips),
                   "routes_by_agency": dict(collections.Counter(r["agency_id"] for r in routes)),
                   "frequency_exact_times": dict(collections.Counter(r["exact_times"] for r in frequencies)),
                   "mapped_route_count": len({r["gtfs_route_id"] for r in crosswalk if r["gtfs_route_id"]})},
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw", type=Path)
    p.add_argument("--first-at", required=True, type=stamp)
    p.add_argument("--repeat-at", required=True, type=stamp)
    a = p.parse_args()
    print(json.dumps(audit(a.raw, a.first_at, a.repeat_at), indent=2, sort_keys=True))
