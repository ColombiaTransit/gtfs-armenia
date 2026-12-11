import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from review_calarca_orientation import ordinary_bus_lanes,ordered_matches

class CalarcaOrientationTests(unittest.TestCase):
    def test_bus_lane_not_temporal(self):
        rows=[{"id":1,"tags":{"oneway":"yes","busway:right":"lane","lanes:bus":"2"}}]
        clean,counts=ordinary_bus_lanes(rows)
        self.assertEqual(clean[0]["tags"],{"oneway":"yes"})
        self.assertEqual(counts,{"busway:right":1,"lanes:bus":1})
        self.assertIn("busway:right",rows[0]["tags"])
    def test_temporal_and_contraflow_preserved(self):
        for tags in ({"oneway":"yes","busway:right":"lane","access:conditional":"no @ (Mo-Fr)"},{"oneway":"yes","busway:right":"opposite_lane"},{"oneway":"yes","busway:right":"lane","oneway:bus":"no"}):
            self.assertEqual(ordinary_bus_lanes([{"tags":tags}])[0][0]["tags"],tags)
    def test_ordered_street_matches(self):
        rows=[{"name":"Carrera 19","local_m":1},{"name":"Calle 2 A","local_m":2},{"name":"Carrera 19","local_m":3}]
        self.assertEqual([x["chainage_m"] for x in ordered_matches(rows,["Calle 2","Carrera 19"])],[2,3])
