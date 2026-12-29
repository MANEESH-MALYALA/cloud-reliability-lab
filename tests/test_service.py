import tempfile
import unittest
from pathlib import Path
from app.service import Metrics
from scripts.lab_experiment import run


class MetricsTests(unittest.TestCase):
    def test_metrics_are_bounded_and_histogram_is_cumulative(self):
        m = Metrics()
        m.record("api_status", 200, 0.02)
        m.record("api_status", 503, 0.15, "timeout")
        rendered = m.render()
        self.assertIn('lab_http_requests_total{route="api_status",status="503"} 1', rendered)
        self.assertIn('lab_upstream_failures_total{cause="timeout"} 1', rendered)
        self.assertIn('lab_http_request_duration_seconds_bucket{route="api_status",le="0.025"} 1', rendered)
        self.assertIn('lab_http_request_duration_seconds_bucket{route="api_status",le="+Inf"} 2', rendered)
        self.assertIn('lab_http_request_duration_seconds_count{route="api_status"} 2', rendered)


class ProcessDrillTests(unittest.TestCase):
    def test_incident_recovery(self):
        with tempfile.TemporaryDirectory() as directory:
            results = run(directory)
            self.assertEqual(len(results["scenarios"]), 2)
            for scenario in results["scenarios"]:
                self.assertEqual(scenario["failure"]["liveness"]["status"], 200)
                self.assertEqual(scenario["failure"]["request"]["status"], 503)
                self.assertEqual(scenario["recovery"]["request"]["status"], 200)
            self.assertTrue((Path(directory) / "metrics.prom").exists())


if __name__ == "__main__":
    unittest.main()
