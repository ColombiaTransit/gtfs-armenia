import math
import sys
import unittest
from collections import defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_gtfs as b


def dist(a, c):
    return math.hypot((a[0] - c[0]) * 110580, (a[1] - c[1]) * 110890)


class FeedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = b.build(date(2026, 12, 22))
        cls.stops = {s["stop_id"]: (float(s["stop_lat"]), float(s["stop_lon"])) for s in cls.t["stops"]}
        cls.lines, cls.patterns = defaultdict(list), defaultdict(list)
        for p in cls.t["shapes"]:
            cls.lines[p["shape_id"]].append((float(p["shape_dist_traveled"]), float(p["shape_pt_lat"]), float(p["shape_pt_lon"])))
        for r in b.read("patterns"):
            cls.patterns[r["pattern_id"]].append((r["stop_id"], float(r["shape_dist_traveled"])))

    def test_counts(self):
        self.assertEqual((len(self.t["routes"]), len(self.patterns), len(self.lines)), (43, 65, 65))
        self.assertEqual({s["stop_id"] for s in self.t["stop_times"]}, set(self.stops))
        for pid, stops in self.patterns.items():
            self.assertGreaterEqual(len(stops), 15, pid)

    def test_stops_lie_on_their_line(self):
        for pid, stops in self.patterns.items():
            line = self.lines[pid]
            for sid, s in stops:
                i = max(1, next((i for i, p in enumerate(line) if p[0] >= s), len(line) - 1))
                p, q = line[i - 1], line[i]
                f = (s - p[0]) / ((q[0] - p[0]) or 1)
                self.assertLess(dist((p[1] + f * (q[1] - p[1]), p[2] + f * (q[2] - p[2])), self.stops[sid]), 61, (pid, sid))

    def test_distances_match_the_line(self):
        for pid, line in self.lines.items():
            for p, q in zip(line, line[1:]):
                self.assertLess(abs(dist(p[1:], q[1:]) - (q[0] - p[0])), 3, pid)
            for (_, x), (_, y) in zip(self.patterns[pid], self.patterns[pid][1:]):
                self.assertGreater(y, x, pid)

    def test_loops_and_directions(self):
        directions = defaultdict(set)
        for r in b.read("patterns"):
            directions[r["route_id"]].add((r["pattern_id"], r["direction_id"]))
        for rid, found in directions.items():
            loop = rid.startswith("basa") or rid == "cooburquin-expresa"
            self.assertEqual(len(found), 1 if loop else 2, rid)
            ends = [self.patterns[p] for p, _ in sorted(found)]
            if loop:
                self.assertLess(dist(self.stops[ends[0][0][0]], self.stops[ends[0][-1][0]]), 350, rid)
            else:
                self.assertLess(dist(self.stops[ends[0][-1][0]], self.stops[ends[1][0][0]]), 900, rid)
                self.assertLess(dist(self.stops[ends[1][-1][0]], self.stops[ends[0][0][0]]), 900, rid)
        for pid, stops in self.patterns.items():
            self.assertTrue(all(x[0] != y[0] for x, y in zip(stops, stops[1:])), pid)

    def test_buses_follow_the_one_way_streets_in_the_centre(self):
        # Carrera 18 runs north-east, Carrera 19 (Avenida Guillermo León Valencia) south-west.
        streets = [((4.53366, -75.67618), (4.53804, -75.67132), 1), ((4.53419, -75.67665), (4.53854, -75.67180), -1)]
        seen = 0
        for pid, line in self.lines.items():
            for p, q in zip(line, line[1:]):
                m = ((p[1] + q[1]) / 2, (p[2] + q[2]) / 2)
                for a, c, way in streets:
                    d = ((c[0] - a[0]) / dist(a, c), (c[1] - a[1]) / dist(a, c))
                    along = (m[0] - a[0]) * 110580 * d[0] * 110580 + (m[1] - a[1]) * 110890 * d[1] * 110890
                    across = abs((m[0] - a[0]) * 110580 * d[1] * 110890 - (m[1] - a[1]) * 110890 * d[0] * 110580)
                    move = (q[1] - p[1]) * 110580 * d[0] * 110580 + (q[2] - p[2]) * 110890 * d[1] * 110890
                    if 30 < along < dist(a, c) - 30 and across < 20 and abs(move) > 25:
                        seen += 1
                        self.assertGreater(move * way, 0, (pid, m))
        self.assertGreater(seen, 100)

    def test_no_line_uses_the_closed_road(self):
        # Carrera 19 near Coliseo del Café is closed to buses until about August 2027.
        a, c = (4.54511, -75.66624), (4.54629, -75.66669)
        for pid, line in self.lines.items():
            for p, q in zip(line, line[1:]):
                for f in (0, .25, .5, .75):
                    m = (p[1] + f * (q[1] - p[1]), p[2] + f * (q[2] - p[2]))
                    self.assertGreater(min(dist(m, a), dist(m, c)), 25, pid)

    def test_public_names(self):
        for s in self.t["stops"]:
            self.assertNotRegex(s["stop_name"].lower(), r"^$|paradero|estimada|rural|t[eé]cnico")

    def test_no_gaps_or_detours_between_stops(self):
        for pid, stops in self.patterns.items():
            for (a, x), (c, y) in zip(stops, stops[1:]):
                self.assertLess(y - x, 1600, (pid, a, c))

    def test_headsign_changes_once_on_loops(self):
        signs = defaultdict(list)
        for r in b.read("patterns"):
            signs[r["pattern_id"]].append(r["headsign"])
        for pid, s in signs.items():
            self.assertEqual(sum(x != y for x, y in zip(s, s[1:])), 1 if pid in {r["route_id"] for r in b.read("routes")} else 0, pid)

    def test_speeds_are_plausible(self):
        last = {}
        for r in b.read("patterns"):
            last[r["pattern_id"]] = float(r["shape_dist_traveled"]) / max(1, int(r["run_seconds"])) * 3.6
        for pid, speed in last.items():
            self.assertTrue(11 < speed < 24, (pid, speed))

    def test_frequencies_and_calendar(self):
        last = {}
        for f in self.t["frequencies"]:
            self.assertLess(f["start_time"], f["end_time"])
            self.assertGreaterEqual(f["start_time"], last.get(f["trip_id"], ""))
            last[f["trip_id"]] = f["end_time"]
        added = {r["date"] for r in self.t["calendar_dates"] if r["exception_type"] == 1 and r["service_id"] == "sunday"}
        self.assertEqual(added, {"20261225", "20270101", "20270111"})

    def test_one_fare_per_day(self):
        def fare(day, t=self.t):
            on = {r["service_id"] for r in t["calendar_dates"] if r["date"] == day}
            groups = {r["timeframe_group_id"] for r in t["timeframes"] if r["service_id"] in on}
            ids = [r["fare_product_id"] for r in t["fare_leg_rules"] if r["from_timeframe_group_id"] in groups]
            return [r["amount"].removesuffix(".00") for r in t["fare_products"] if r["fare_product_id"] in ids]
        for day, amount in {"20261222": "3200", "20261225": "3300", "20261227": "3300", "20261231": "3200", "20270101": "3300",
                            "20270102": "3500", "20270103": "3600", "20270111": "3600", "20270112": "3500"}.items():
            self.assertEqual(fare(day), [amount], day)
        later = b.build(date(2027, 2, 1))
        self.assertEqual({r["amount"] for r in later["fare_products"]}, {"3500.00", "3600.00"})
        for t in (self.t, later):
            days = [r["date"] for r in t["calendar_dates"] if r["service_id"].startswith("fare-")]
            self.assertEqual(len(days), len(set(days)))
        with_fare = {r["route_id"] for r in self.t["route_networks"]}
        self.assertEqual(len(with_fare), 38)
        self.assertNotIn("basa-24", with_fare)


if __name__ == "__main__":
    unittest.main()
