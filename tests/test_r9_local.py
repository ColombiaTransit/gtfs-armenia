import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from repair_r9_local import repair_interval,metrics,xy
from shapely.geometry import LineString
class R9LocalTests(unittest.TestCase):
    def test_only_split_failed_spans(self):
        line=LineString([(0,0),(1000,0)])
        def probe(ref,mode):
            return {"accepted":ref.length<=500},[[0,0],[1,1]]
        rows=repair_interval(line,0,1000,probe)
        self.assertEqual(len(rows),2)
        self.assertTrue(all(r["accepted"] for r in rows))
        self.assertEqual([(r["start_m"],r["end_m"]) for r in rows],[(0,500),(500,1000)])
    def test_unresolved_limit(self):
        line=LineString([(0,0),(1000,0)])
        rows=repair_interval(line,0,1000,lambda ref,mode:({"accepted":False},None))
        self.assertEqual(len(rows),8)
        self.assertFalse(any(r["accepted"] for r in rows))
    def test_detour_rejected(self):
        a,b=(-75.7,4.5),(-75.7,4.507)
        ref=LineString([xy(a),xy(b)])
        self.assertTrue(metrics(ref,[a,b],90)["accepted"])
        self.assertFalse(metrics(ref,[a,(-75.696,4.5035),b],90)["accepted"])
    def test_wrong_direction_rejected(self):
        a,b=(-75.7,4.5),(-75.7,4.507)
        self.assertFalse(metrics(LineString([xy(a),xy(b)]),[b,a],90)["accepted"])
