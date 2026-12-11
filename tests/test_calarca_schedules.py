import unittest,math,json,tempfile,hashlib
from pathlib import Path
from generate import CALARCA_OPS,CALARCA_WINDOW,load_calarca,P

class CalarcaScheduleTests(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(CALARCA_OPS,{'R24':(60,12,5),'R25':(83,20,5)})
        self.assertEqual(CALARCA_WINDOW,('05:30:00','21:00:00'))
        for cycle,headway,fleet in CALARCA_OPS.values():
            self.assertEqual(math.ceil(cycle/headway),fleet)
    def test_incomplete_route_held(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            row={'route_id':'R25','final':{'geometry_accepted':False},'assembled_coverage_pct':99.34}
            (folder/'report.json').write_text(json.dumps({'source_sha256':hashlib.sha256((P/'data/shapes.json').read_bytes()).hexdigest(),'routes':[row]}))
            (folder/'review.geojson').write_text('{"features":[]}')
            self.assertEqual(load_calarca(folder)[0],{})
