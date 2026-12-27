import unittest
from audit_basa_realtime import route_id, stamp, vehicle_stats, compare


class AuditTests(unittest.TestCase):
    def test_numeric(self):
        row = {"polyPasa": "4", "rutaPasa": "RUTA_4"}
        self.assertEqual(route_id(row, {"basa-4"}), "basa-4")
        self.assertIsNone(route_id(row, set()))

    def test_expresa(self):
        ids = {"basa-expresa-simon-bolivar", "basa-expresa-gibraltar"}
        self.assertEqual(route_id({"polyPasa": "Expresa Gib", "rutaPasa": "RUTA_EXPRESA"}, ids),
                         "basa-expresa-gibraltar")
        self.assertIsNone(route_id({"polyPasa": "?", "rutaPasa": "RUTA_EXPRESA"}, ids))

    def test_no_portugalito_guess(self):
        self.assertIsNone(route_id({"polyPasa": "PORTUGALITO", "rutaPasa": "PORTUGALITO"}, set()))

    def test_freshness_and_future(self):
        rows = [{"fecha_gps": "2026-12-27 03:00:00", "ruta": "RUTA_2"},
                {"fecha_gps": "2026-12-27 03:01:01", "ruta": "SIN RUTA"}]
        out = vehicle_stats(rows, stamp("2026-12-27T08:01:00+00:00"))
        self.assertEqual(out["assigned_fresh_90s"], 1)
        self.assertEqual(out["future_timestamps"], 1)
        self.assertEqual(out["freshness_seconds"]["90"], 1)

    def test_compare_duplicate_and_privacy(self):
        a = [{"placa": "test-key", "fecha_gps": "2026-12-27 03:00:00"}]
        b = [{"placa": "test-key", "fecha_gps": "2026-12-27 03:00:01"}]
        self.assertEqual(compare(a, b)["timestamps_advanced"], 1)
        self.assertEqual(compare(a + a, b)["matched_unique_keys"], 0)
        self.assertNotIn("test-key", str(compare(a, b)))


if __name__ == "__main__":
    unittest.main()
