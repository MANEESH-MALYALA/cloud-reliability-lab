# RCA-002: Upstream response timeout

**Status:** Resolved in controlled local lab; not an employer incident.

## Summary and impact

The gateway was tested with a synthetic upstream dependency. The controlled failure produced a 503 response for the API and readiness probe while liveness remained 200. Only the scripted test requests were affected; there was no customer traffic or measured production downtime.

## Observed sequence

| Phase | Liveness | Readiness | API | API round-trip |
|---|---:|---:|---:|---:|
| Baseline | 200 | 200 | 200 | 3.97 ms |
| Injected fault | 200 | 503 | 503 | 157.34 ms |
| Recovery | 200 | 200 | 200 | 27.60 ms |

The single-request timings were recorded by a loopback client, not p95/p99 or a sustained benchmark. See [raw observations](../../evidence/drill-results.json).

## Root cause

The synthetic dependency was restarted with 0.45 seconds of injected response delay, exceeding the gateway's 0.15 second timeout. The dependency process was running, but its response exceeded the caller's budget. The structured gateway log recorded the bounded failure reason `timeout` and the Prometheus counter incremented for the same cause.

## Detection and diagnosis

- Compare `/healthz`, `/readyz` and `/api/status` rather than treating liveness as end-to-end availability.
- Inspect [gateway logs](../../evidence/gateway.log) for the 503 cause and [metrics](../../evidence/metrics.prom) for failure counters.
- The automated drill asserts the expected response and failure reason. The Prometheus server/alert notification path was not part of this Python-only experiment.

## Mitigation and verification

Remove the injected delay and restart the dependency with its baseline configuration. Do not increase the caller timeout without studying the dependency budget. The scripted recovery observed a 200 for both readiness and API, with liveness still 200. A separate process-level test asserts this sequence. No cloud service was deployed as part of this exercise.

## Preventive follow-up

Track latency histograms and timeout rates with representative traffic; consider tested circuit breaking/backpressure, dependency budgets and limited jittered retries only when appropriate. These are proposals, not implemented or production-tested features.

## Reproduce

From repository root: `python scripts/lab_experiment.py --output my-drill-results`. The script runs both fault scenarios using fresh local ports and cleans up its processes.
