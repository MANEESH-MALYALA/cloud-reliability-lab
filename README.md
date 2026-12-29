# Cloud Reliability Lab

A production-style **learning project** demonstrating infrastructure as code, continuous integration and delivery, dependency-aware health checks, monitoring, and evidence-based incident response. The application is a deliberately small synthetic HTTP gateway, not an employer system or customer-facing production service.

## What this shows

| Area | Implementation |
|---|---|
| Infrastructure | AWS Terraform design: VPC, two AZs, restricted ALB, ECS Fargate, IAM execution role, CloudWatch logs and alarms |
| Delivery | GitHub Actions: unit/integration tests, Terraform mock plan, Compose smoke test; manual release to GHCR by immutable digest |
| Reliability | Separate liveness/readiness probes, bounded upstream timeout, structured logs and deployment rollback configuration |
| Observability | Prometheus request counters, latency histogram, bounded failure reasons and example alerts; CloudWatch alarms in AWS design |
| Incident response | Two **executed loopback lab drills**, recorded evidence, and written RCAs |

## Architecture

```mermaid
flowchart LR
  Client[Client] --> Gateway[HTTP gateway :8080]
  Gateway --> Dependency[Synthetic dependency :8081]
  Prom[Prometheus :9090] -->|scrape /metrics| Gateway
  Gateway --> Logs[Structured JSON logs]
  CI[GitHub Actions] --> Tests[Tests + IaC validation + container smoke]
  Tests --> Release[Manual verified image delivery]
```

The local containers use a private Compose network; only gateway and Prometheus ports are bound to the host loopback. In the proposed AWS deployment the dependency runs as a sidecar in each ECS task; two tasks span two subnets; the ALB routes traffic based on readiness. AWS Prometheus is not deployed by this Terraform; CloudWatch provides ALB metrics and container logs instead.

## Start locally — no Docker or AWS account required

Requires Python 3.12 (standard library only). From the repository root:

```bash
python -m unittest discover -v
python scripts/lab_experiment.py --output evidence
```

On Windows, use `py -3` instead of `python` if necessary. The drill creates short-lived loopback processes, uses available local ports, asserts status transitions and metrics, records results, and terminates its own processes. A stopped upstream may return either `unreachable` or `timeout` depending on OS socket behavior; the slow-upstream drill must report `timeout` while the process remains running. CI tests the Python drills on Linux and Windows. Running the experiment overwrites its own evidence files in the specified directory; use a separate output directory to preserve the checked-in run.

### Run manually and understand the service

Terminal A:

```bash
python -m app.service dependency
```

Terminal B:

```bash
python -m app.service gateway
```

Terminal C (PowerShell users can use `curl.exe`):

```bash
curl http://127.0.0.1:8080/healthz
curl http://127.0.0.1:8080/readyz
curl http://127.0.0.1:8080/api/status
curl http://127.0.0.1:8080/metrics
```

Stop only your lab dependency (Ctrl+C in terminal A). Recheck the endpoints: liveness stays 200, readiness and API return 503, and the metrics/logs record the failure. Restart the dependency and verify recovery. Stop both processes with Ctrl+C when finished.

## Optional container monitoring

With Docker Engine and Compose installed:

```bash
docker compose up -d --build --wait
curl http://127.0.0.1:8080/api/status
curl http://127.0.0.1:8080/metrics
docker compose exec -T prometheus promtool check rules /etc/prometheus/alerts.yml
```

Open http://localhost:9090 and query:

- `up{job="gateway"}`
- `sum by (status) (rate(lab_http_requests_total{route="api_status"}[1m]))`
- `histogram_quantile(0.95, sum by (le) (rate(lab_http_request_duration_seconds_bucket{route="api_status"}[1m])))`

Generate requests actively; a quiet service does not produce enough observations for a meaningful latency quantile. The example alerts use short windows for a lab, not production SLOs. See [the runbook](docs/runbook.md).

```bash
docker compose down --volumes
```

## Terraform checks (no AWS deployment)

Install Terraform 1.7+; the workflow uses 1.10.5. Provider download requires internet access. Mock provider tests do not need AWS credentials.

```bash
cd infra
terraform fmt -recursive
terraform init -backend=false -input=false
terraform validate
terraform test
```

**Do not run `terraform apply` just to demonstrate the project.** The cloud architecture incurs charges when deployed. Read [AWS design and cost controls](docs/aws-design.md) before any authorized deployment.

## Delivery workflow

Every push and pull request runs Python tests and reproduces incident evidence, validates the Terraform configuration with mocked plans, and builds/smoke-tests the Compose stack. A separate manually dispatched release workflow repeats the gates before publishing a container image to GitHub Container Registry, tagged by commit SHA, and records its immutable digest. No workflow automatically deploys to AWS. The release is an artifact-delivery pipeline, not evidence of a live cloud rollout. A real deployment would need approved credentials, infrastructure state, budget and an image accessible by ECS.

## Incident evidence

- [RCA-001 — Dependency process outage](docs/incidents/RCA-001-dependency-outage.md)
- [RCA-002 — Upstream timeout](docs/incidents/RCA-002-upstream-timeout.md)
- [Recorded drill observations](evidence/drill-results.json)
- [Recorded Prometheus metrics](evidence/metrics.prom)
- [Structured gateway log](evidence/gateway.log)
- [Local validation report](evidence/validation.txt)

## What is and isn't proven

The checked-in Python evidence is from real controlled lab processes, with recorded HTTP responses and local elapsed times. It does not establish real-world availability, customer impact, production scale, cost savings or p95 latency. Terraform, Compose, Prometheus and GHCR release are implementation files until their respective tool/runtime checks pass; review actual GitHub Actions results. The gateway is a standard-library demo; a real production app needs a hardened runtime, authentication/TLS, capacity controls, load testing, audited dependencies, proper secrets and security review.

Use this project as an interview discussion only after reproducing the drills and explaining the choices yourself. No external credentials or employer material belong in this repository.
