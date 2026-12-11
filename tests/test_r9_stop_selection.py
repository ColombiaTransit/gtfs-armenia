import unittest
from shapely.geometry import Point
from scripts.review_network import stop_passages,r9_stop_selection

class R9StopSelectionTests(unittest.TestCase):
    def setUp(self):
        self.line=[(0,0),(0,200),(-20,200),(-20,0)]
    def test_right_side_selected(self):
        p=Point(5,100)
        hit,kind=r9_stop_selection(self.line,p,stop_passages(self.line,p))
        self.assertEqual(kind,"right_side_opposing_passage_candidate")
        self.assertAlmostEqual(hit[2],100)
    def test_equal_distance_unresolved(self):
        p=Point(-10,100)
        hit,kind=r9_stop_selection(self.line,p,stop_passages(self.line,p))
        self.assertIsNone(hit)
    def test_left_only_unresolved(self):
        p=Point(-4,100)
        hit,kind=r9_stop_selection(self.line,p,stop_passages(self.line,p))
        self.assertIsNone(hit)
    def test_terminal_unresolved(self):
        p=Point(4,5)
        hit,kind=r9_stop_selection(self.line,p,stop_passages(self.line,p))
        self.assertIsNone(hit)
