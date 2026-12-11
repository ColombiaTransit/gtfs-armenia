import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from review_network import shape_coords,stop_passages
from shapely.geometry import Point
class NetworkQATests(unittest.TestCase):
    def test_multiple_passages(self):
        line=[(0,0),(100,0),(100,20),(0,20)]
        p=stop_passages(line,Point(50,5),30)
        self.assertEqual(len(p),2)
        self.assertAlmostEqual(p[0][2],50)
        self.assertAlmostEqual(p[1][2],170)
    def test_adjacent_segments_are_one_passage(self):
        p=stop_passages([(0,0),(50,0),(100,0)],Point(50,2),30)
        self.assertEqual(len(p),1)
    def test_reverse_deduplicate(self):
        rows=[{"cx":4.5,"cy":-75.7},{"cx":4.5,"cy":-75.7},{"cx":4.6,"cy":-75.6}]
        self.assertEqual(shape_coords(rows,"R1"),[(-75.6,4.6),(-75.7,4.5)])
    def test_reject_outlier(self):
        with self.assertRaises(ValueError):shape_coords([{"cx":0,"cy":0}],"R1")
