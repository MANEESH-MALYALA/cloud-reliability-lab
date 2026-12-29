"""Run controlled process-level incident drills and write genuine evidence."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def request(base, path):
    start = time.monotonic()
    try:
        with urlopen(base + path, timeout=3) as response:
            code, body = response.status, response.read().decode()
    except HTTPError as exc:
        code, body = exc.code, exc.read().decode()
    return {"status": code, "elapsed_ms": round((time.monotonic() - start) * 1000, 2),
            "body": body if path == "/metrics" else json.loads(body)}


def start_process(role, port, logfile, **settings):
    env = os.environ.copy()
    env.update(HOST="127.0.0.1", PORT=str(port), METRICS_ENABLED="true")
    env.update({key: str(value) for key, value in settings.items()})
    with logfile.open("a", encoding="utf-8") as log:
        process = subprocess.Popen([sys.executable, "-m", "app.service", role], cwd=ROOT,
                                   env=env, stdout=log, stderr=log)
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"{role} exited; inspect {logfile}")
        try:
            if request(base, "/healthz")["status"] == 200:
                return process
        except OSError:
            time.sleep(0.05)
    stop_process(process)
    raise RuntimeError(f"{role} did not start")


def stop_process(process):
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(3)


def expect(result, status, reason=None):
    assert result["status"] == status, result
    if reason is not None:
        allowed = (reason,) if isinstance(reason, str) else tuple(reason)
        assert result["body"]["reason"] in allowed, result
    return result


def observe(base, expected, reason=None):
    return {
        "liveness": expect(request(base, "/healthz"), 200),
        "readiness": expect(request(base, "/readyz"), expected, reason),
        "request": expect(request(base, "/api/status"), expected, reason),
    }


def verify_failure_metrics(metrics, scenarios):
    """Require exactly the failure counters observed in both incident probes."""
    counts = Counter(
        scenario["failure"][probe]["body"]["reason"]
        for scenario in scenarios
        for probe in ("readiness", "request")
    )
    expected = {f'lab_upstream_failures_total{{cause="{cause}"}} {count}'
                for cause, count in counts.items()}
    actual = {line for line in metrics.splitlines()
              if line.startswith("lab_upstream_failures_total{")}
    assert actual == expected, (actual, expected)


def run(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    for name in ("gateway.log", "dependency.log"):
        (output / name).write_text("")
    dep_port, gateway_port = free_port(), free_port()
    while gateway_port == dep_port:
        gateway_port = free_port()
    base = f"http://127.0.0.1:{gateway_port}"
    dep = gateway = None
    results = {"scope": "Controlled loopback lab; not production traffic or employer incidents.",
               "timeout_seconds": 0.15, "injected_delay_seconds": 0.45, "scenarios": []}
    try:
        dep = start_process("dependency", dep_port, output / "dependency.log")
        gateway = start_process("gateway", gateway_port, output / "gateway.log",
                                UPSTREAM_URL=f"http://127.0.0.1:{dep_port}/data",
                                UPSTREAM_TIMEOUT_SECONDS=0.15)
        baseline = observe(base, 200)
        stop_process(dep)
        assert dep.poll() is not None, "Dependency did not stop"
        dep = None
        # A closed loopback port can return refusal immediately or time out
        # before the OS reports refusal (notably on Windows). The process
        # being stopped, the 503s, and subsequent recovery are the invariant.
        outage = observe(base, 503, ("unreachable", "timeout"))
        dep = start_process("dependency", dep_port, output / "dependency.log")
        recovery = observe(base, 200)
        results["scenarios"].append({"id": "RCA-001", "event": "dependency process stopped",
                                     "baseline": baseline, "failure": outage, "recovery": recovery})

        baseline = observe(base, 200)
        stop_process(dep)
        dep = start_process("dependency", dep_port, output / "dependency.log",
                            DEPENDENCY_DELAY_SECONDS=0.45)
        latency = observe(base, 503, "timeout")
        assert dep.poll() is None, "Slow dependency must remain running"
        stop_process(dep)
        dep = start_process("dependency", dep_port, output / "dependency.log")
        recovery = observe(base, 200)
        results["scenarios"].append({"id": "RCA-002", "event": "dependency response delay exceeded deadline",
                                     "baseline": baseline, "failure": latency, "recovery": recovery})

        metrics = request(base, "/metrics")
        assert metrics["status"] == 200
        verify_failure_metrics(metrics["body"], results["scenarios"])
        metric_lines = set(metrics["body"].splitlines())
        for route in ("api_status", "readyz"):
            assert f'lab_http_requests_total{{route="{route}",status="503"}} 2' in metric_lines
            assert f'lab_http_requests_total{{route="{route}",status="200"}} 4' in metric_lines
        (output / "metrics.prom").write_text(metrics["body"])
        (output / "drill-results.json").write_text(json.dumps(results, indent=2) + "\n")
        print("PASS: two live process-level drills; liveness, readiness, request status and metrics verified.")
        return results
    finally:
        stop_process(gateway)
        stop_process(dep)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "evidence")
    args = parser.parse_args()
    run(args.output)
