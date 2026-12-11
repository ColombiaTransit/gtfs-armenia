import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from repair_long_segments import assess,route_url
class TargetedRepairTests(unittest.TestCase):
    def test_exact(self):
        a,b=(-75.7,4.5),(-75.7,4.507)
        self.assertTrue(assess(a,b,[a,b])["accepted"])
    def test_detour_rejected(self):
        a,b=(-75.7,4.5),(-75.7,4.507)
        self.assertFalse(assess(a,b,[a,(-75.697,4.5035),b])["accepted"])
    def test_wrong_endpoint_rejected(self):
        a,b=(-75.7,4.5),(-75.7,4.507)
        self.assertFalse(assess(a,b,[(-75.7,4.5005),b])["accepted"])
    def test_url(self):
        self.assertEqual(route_url("https://example.com/api/graphhopper/route"),"https://example.com/api/graphhopper/route")
