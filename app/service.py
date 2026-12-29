"""Small, observable HTTP gateway and controlled demo dependency.

Uses the Python standard library. The dependency is synthetic, not a real customer system.
"""
import argparse
import json
import logging
import math
import os
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import urlopen

LOG = logging.getLogger("reliability_lab")
BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5)


class Metrics:
    def __init__(self):
        self.lock = threading.Lock()
        self.requests = Counter()
        self.durations = Counter()
        self.sums = Counter()
        self.failures = Counter()

    def record(self, route, status, elapsed, cause=None):
        with self.lock:
            self.requests[route, status] += 1
            self.sums[route] += elapsed
            for bucket in (*BUCKETS, float("inf")):
                if elapsed <= bucket:
                    self.durations[route, bucket] += 1
            if cause:
                self.failures[cause] += 1

    def render(self):
        with self.lock:
            lines = [
                "# HELP lab_http_requests_total HTTP requests by route and status.",
                "# TYPE lab_http_requests_total counter",
            ]
            lines += [f'lab_http_requests_total{{route="{route}",status="{status}"}} {value}'
                      for (route, status), value in sorted(self.requests.items())]
            lines += ["# HELP lab_upstream_failures_total Upstream failures by cause.",
                      "# TYPE lab_upstream_failures_total counter"]
            lines += [f'lab_upstream_failures_total{{cause="{cause}"}} {value}'
                      for cause, value in sorted(self.failures.items())]
            lines += ["# HELP lab_http_request_duration_seconds Request duration.",
                      "# TYPE lab_http_request_duration_seconds histogram"]
            for route, total in sorted(self.sums.items()):
                for bucket in (*BUCKETS, float("inf")):
                    label = "+Inf" if math.isinf(bucket) else str(bucket)
                    count = self.durations[route, bucket]
                    lines.append(f'lab_http_request_duration_seconds_bucket{{route="{route}",le="{label}"}} {count}')
                lines.append(f'lab_http_request_duration_seconds_sum{{route="{route}"}} {total:.9f}')
                lines.append(f'lab_http_request_duration_seconds_count{{route="{route}"}} {self.durations[route, float("inf")]}')
            return "\n".join(lines) + "\n"


def fetch_upstream(url, timeout):
    try:
        with urlopen(url, timeout=timeout) as response:
            body = response.read(65537)
            if len(body) > 65536:
                return None, "invalid_response"
            data = json.loads(body)
            if not isinstance(data, dict) or data.get("status") != "ok":
                return None, "invalid_response"
            return data, None
    except (TimeoutError,):
        return None, "timeout"
    except HTTPError:
        return None, "http_error"
    except URLError as exc:
        return None, "timeout" if isinstance(exc.reason, TimeoutError) else "unreachable"
    except (OSError, ValueError):
        return None, "invalid_response"


def make_handler(role, upstream_url, timeout, delay, metrics_enabled=True):
    metrics = Metrics()

    class Handler(BaseHTTPRequestHandler):
        server_version = "ReliabilityLab"
        sys_version = ""

        def log_message(self, *args):
            # We emit structured records below rather than access logs with client data.
            pass

        def reply(self, status, payload, content_type="application/json"):
            data = payload.encode() if isinstance(payload, str) else json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass  # A bounded upstream client may have timed out.

        def do_GET(self):
            path = urlsplit(self.path).path
            start = time.monotonic()
            cause = None
            if path == "/healthz":
                self.reply(200, {"status": "ok", "role": role})
                return
            if role == "dependency" and path == "/data":
                time.sleep(delay)
                self.reply(200, {"status": "ok", "source": "demo_dependency"})
                return
            if role == "gateway" and path == "/metrics" and metrics_enabled:
                self.reply(200, metrics.render(), "text/plain; version=0.0.4; charset=utf-8")
                return
            if role == "gateway" and path in ("/readyz", "/api/status"):
                _, cause = fetch_upstream(upstream_url, timeout)
                status = 503 if cause else 200
                payload = {"status": "unavailable", "reason": cause} if cause else {"status": "ok"}
                route = "readyz" if path == "/readyz" else "api_status"
            else:
                status, route, payload = 404, "not_found", {"error": "not_found"}
            elapsed = time.monotonic() - start
            metrics.record(route, status, elapsed, cause)
            LOG.info(json.dumps({"event": "http_request", "route": route, "status": status,
                                 "duration_ms": round(elapsed * 1000, 2), "cause": cause}))
            self.reply(status, payload)

    return Handler


def positive_float(name, default, allow_zero=False):
    value = float(os.environ.get(name, default))
    if not math.isfinite(value) or value < 0 or (not allow_zero and value == 0):
        raise ValueError(f"{name} must be finite and {'nonnegative' if allow_zero else 'positive'}")
    return value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=("gateway", "dependency"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    role = args.role
    port = int(os.environ.get("PORT", "8080" if role == "gateway" else "8081"))
    timeout = positive_float("UPSTREAM_TIMEOUT_SECONDS", "0.25")
    delay = positive_float("DEPENDENCY_DELAY_SECONDS", "0", allow_zero=True)
    upstream = os.environ.get("UPSTREAM_URL", "http://127.0.0.1:8081/data")
    if urlsplit(upstream).scheme not in ("http", "https") or not urlsplit(upstream).hostname:
        raise ValueError("UPSTREAM_URL must be an absolute HTTP(S) URL")
    metrics_enabled = os.environ.get("METRICS_ENABLED", "true").lower() == "true"
    server = ThreadingHTTPServer((os.environ.get("HOST", "127.0.0.1"), port),
                                 make_handler(role, upstream, timeout, delay, metrics_enabled))
    LOG.info(json.dumps({"event": "started", "role": role, "port": server.server_port}))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
