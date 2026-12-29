import tempfile
import unittest
from pathlib import Path
from app.service import Metrics
from scripts.lab_experiment import expect, run, verify_failure_metrics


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
    def test_outage_reason_is_portable_but_latency_still_requires_timeout(self):
        for reason in ("unreachable", "timeout"):
            result = {"status": 503, "body": {"reason": reason}}
            self.assertEqual(expect(result, 503, ("unreachable", "timeout")), result)
        with self.assertRaises(AssertionError):
            expect({"status": 503, "body": {"reason": "unreachable"}}, 503, "timeout")
        with self.assertRaises(AssertionError):
            expect({"status": 503, "body": {"reason": "http_error"}}, 503,
                   ("unreachable", "timeout"))

    def test_failure_metrics_match_both_supported_platform_outcomes(self):
        for first_reason in ("unreachable", "timeout"):
            scenarios = [
                {"failure": {probe: {"body": {"reason": reason}}
                             for probe in ("readiness", "request")}}
                for reason in (first_reason, "timeout")
            ]
            metrics = (
                'lab_upstream_failures_total{cause="timeout"} 4\n'
                if first_reason == "timeout" else
                'lab_upstream_failures_total{cause="unreachable"} 2\n'
                'lab_upstream_failures_total{cause="timeout"} 2\n'
            )
            verify_failure_metrics(metrics, scenarios)
            with self.assertRaises(AssertionError):
                verify_failure_metrics(metrics.replace('} 2', '} 3').replace('} 4', '} 5'), scenarios)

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
