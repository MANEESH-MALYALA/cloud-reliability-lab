# RCA-001: Dependency process outage

**Status:** Resolved in controlled local lab; not an employer incident.

## Summary and impact

The gateway was tested with a synthetic upstream dependency. The controlled failure produced a 503 response for the API and readiness probe while liveness remained 200. Only the scripted test requests were affected; there was no customer traffic or measured production downtime.

## Observed sequence

| Phase | Liveness | Readiness | API | API round-trip |
|---|---:|---:|---:|---:|
| Baseline | 200 | 200 | 200 | 11.10 ms |
| Injected fault | 200 | 503 | 503 | 4.33 ms |
| Recovery | 200 | 200 | 200 | 4.43 ms |

The single-request timings were recorded by a loopback client, not p95/p99 or a sustained benchmark. See [raw observations](../../evidence/drill-results.json).

## Root cause

The synthetic dependency process was deliberately stopped. The gateway could not connect to the configured local HTTP endpoint. The gateway process itself remained alive; the dependency was unavailable. The structured gateway log recorded the bounded failure reason `unreachable` and the Prometheus counter incremented for the same cause.

These recorded observations are from the original Linux lab run. On Windows, a stopped listener may instead cause the connection deadline to expire before refusal is reported. A `timeout` response during a confirmed stopped-process drill is therefore also valid. The test still requires a stopped dependency, healthy gateway liveness, a 503 from readiness and the API, an exact match between observed failure reasons and metric counters, and successful recovery after restarting the dependency. The separate slow-dependency drill requires `timeout` while the dependency remains running.

## Detection and diagnosis

- Compare `/healthz`, `/readyz` and `/api/status` rather than treating liveness as end-to-end availability.
- Inspect [gateway logs](../../evidence/gateway.log) for the 503 cause and [metrics](../../evidence/metrics.prom) for failure counters.
- The automated drill asserts the expected response and failure reason. The Prometheus server/alert notification path was not part of this Python-only experiment.

## Mitigation and verification

Restart the stopped dependency with its normal configuration. The scripted recovery observed a 200 for both readiness and API, with liveness still 200. A separate process-level test asserts this sequence. No cloud service was deployed as part of this exercise.

## Preventive follow-up

Add real process supervision and external dependency health/availability alerting in a production environment; test redundancy and failover under controlled load.

## Reproduce

From repository root: `python scripts/lab_experiment.py --output my-drill-results`. The script runs both fault scenarios using fresh local ports and cleans up its processes.
