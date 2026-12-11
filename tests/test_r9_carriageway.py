import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from repair_r9_carriageway import grouped,legal_candidates,evaluate
from repair_r9_local import road_index
from review_r9 import xy
from shapely.geometry import LineString
class CarriagewayTests(unittest.TestCase):
    def test_group_only_adjacent_failures(self):
        rows=[{"accepted":x} for x in (True,False,False,True,False)]
        self.assertEqual(grouped(rows),[[1,2],[4]])
    def test_direction_candidate(self):
        def way(k,lon,one):
            return {"type":"way","id":k,"tags":{"highway":"primary","oneway":one},"geometry":[{"lon":lon,"lat":4.5},{"lon":lon,"lat":4.502}]}
        idx=road_index([way(1,-75.7,"-1"),way(2,-75.69995,"yes")])
        ref=LineString([xy((-75.7,4.5)),xy((-75.7,4.502))])
        self.assertEqual([x["way"] for x in legal_candidates(ref,100,idx)],[2])
    def test_seam_rejected(self):
        a,b=(-75.7,4.5),(-75.7,4.502)
        idx=road_index([{"type":"way","id":1,"tags":{"highway":"primary"},"geometry":[{"lon":a[0],"lat":a[1]},{"lon":b[0],"lat":b[1]}]}])
        ref=LineString([xy(a),xy(b)])
        self.assertTrue(evaluate(ref,[a,b],{"seconds":30},a,b,idx)["accepted"])
        self.assertFalse(evaluate(ref,[a,b],{"seconds":30},(-75.7001,4.5),b,idx)["accepted"])
