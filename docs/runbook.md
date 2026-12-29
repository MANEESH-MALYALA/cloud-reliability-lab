# Operational runbook

## Symptom: HTTP 503, but gateway liveness is 200

1. Confirm scope: `curl /healthz`, `curl /readyz`, and `curl /api/status` using the actual local base URL. Liveness tells you the process can respond; readiness checks whether its dependency works.
2. Inspect structured gateway logs and `/metrics`. Find the bounded cause `unreachable`, `timeout`, `http_error`, or `invalid_response`.
3. For a local dependency outage, inspect the dependency process and its logs. Restart the lab dependency if it was stopped. In Compose, `docker compose ps` and `docker compose logs dependency` establish state; use `docker compose start dependency` only for the lab you've intentionally stopped.
4. For a timeout, compare the upstream response duration with the configured deadline. Restore the normal lab configuration instead of blindly increasing the timeout. Avoid retry storms.
5. Recheck readiness and API responses; verify repeated successful requests and that counters no longer increase for the failure. Historic error counters do not reset on recovery.
6. Record the actual observation, the intervention, and any follow-up. If a cloud deployment were involved, inspect target health, ECS service events, CloudWatch logs and alarm dimensions before touching infrastructure.

## Useful signals

- Availability indicator: successful requests / all eligible API requests over a defined interval. Use enough samples; do not quote an SLO from this small experiment.
- Latency: histogram quantile for API requests with sufficient traffic; high latency and fast errors are different failure modes.
- Saturation: not measured here; add CPU, memory, queue depth and concurrency limits for a real service.
- Error rates: HTTP status distribution plus bounded upstream failure reason. Do not add request IDs or customer identities as Prometheus labels.
- For controlled Compose outage: run `docker compose stop dependency`, generate API requests, inspect the Prometheus alerts, and run `docker compose start dependency` to recover. This was not executed in the Python-only environment.

## Operational ownership

A human validates and approves cloud changes, cost and incident communications. Alert notifications require an actual destination configured and tested; example alert rules alone do not prove incident notification delivery.
