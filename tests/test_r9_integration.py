import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from finalize_r9_residuals import assemble,line,coordinates
from shapely.ops import substring
class R9IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.ref=line([[-75.7,4.5],[-75.7,4.51]])
    def piece(self,a,b):
        return (a,b,coordinates(substring(self.ref,a,b)))
    def test_patch_closes_gap(self):
        ref=self.ref
        pieces,missing,seams=assemble(ref,[self.piece(0,200),self.piece(400,ref.length)],[self.piece(150,450)])
        self.assertFalse(missing)
        self.assertAlmostEqual(sum(b-a for a,b,_ in pieces),ref.length)
        self.assertLess(max(s["gap_m"] for s in seams),.01)
    def test_gap_retained(self):
        _,missing,_=assemble(self.ref,[self.piece(0,200),self.piece(400,self.ref.length)],[])
        self.assertEqual(missing,[[200,400]])
    def test_overlap_rejected(self):
        with self.assertRaises(ValueError):
            assemble(self.ref,[],[self.piece(0,400),self.piece(300,600)])
