import sys,unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from repair_calarca_local import local_qa
class CalarcaLocalTests(unittest.TestCase):
    def test_existing_acceptance_vetoed_by_direction_conflict(self):
        with patch("repair_calarca_local.direction_conflicts",return_value=[{"status":"reverse"}]):
            result=local_qa({"accepted":True},[[0,0],[1,1]],None)
        self.assertFalse(result["accepted"])
    def test_valid_local_geometry_retained(self):
        with patch("repair_calarca_local.direction_conflicts",return_value=[]):
            self.assertTrue(local_qa({"accepted":True},[[0,0],[1,1]],None)["accepted"])
    def test_failed_geometry_not_promoted(self):
        with patch("repair_calarca_local.direction_conflicts",return_value=[]) as audit:
            self.assertFalse(local_qa({"accepted":False},[[0,0],[1,1]],None)["accepted"])
            audit.assert_not_called()
