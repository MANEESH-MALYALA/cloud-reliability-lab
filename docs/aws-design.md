# AWS architecture proposal and safe deployment boundaries

```mermaid
flowchart TD
  C[Approved CIDR client] --> A[Restricted internet-facing ALB]
  subgraph VPC[Dedicated VPC]
    A --> T1[ECS Fargate task AZ 1]
    A --> T2[ECS Fargate task AZ 2]
    T1 --> D1[Local dependency sidecar]
    T2 --> D2[Local dependency sidecar]
  end
  T1 --> L[CloudWatch logs]
  T2 --> L
  A --> M[CloudWatch ALB alarms]
  M --> S[Optional existing SNS topic]
```

## Design choices and trade-offs

- Two subnets and two tasks are a modest redundant service configuration. This is not proven multi-AZ failover or a production availability claim.
- The ALB uses readiness; ECS container health uses liveness. The task sidecar is synthetic and co-located, so this is not a real external service architecture.
- Tasks have public IP addresses to pull an approved image and deliver logs over HTTPS without a paid NAT gateway. Their gateway ingress is restricted by ALB security-group reference; no SSH or public task ingress is configured. The ALB restricts clients to a supplied IPv4 CIDR. This is a lab compromise, not a recommended enterprise internet architecture.
- HTTP only, restricted lab access, no credentials, no personal information. For real usage require HTTPS with ACM, private task subnets with a suitable egress strategy, authentication, rate limiting/WAF as appropriate, image scanning, backup/state recovery and security review.
- Container filesystem is read-only and the image runs as an unprivileged user. The ECS execution role handles image pulls and logs; the app does not get a task role or AWS privileges. No AWS credentials are stored.
- Use a verified existing immutable image digest, preferably from ECR. GHCR images would need anonymous public pull or approved registry authentication; the release workflow does not configure AWS registry credentials.
- CloudWatch log retention is 14 days, target 5xx and unhealthy-target alarms are configured. SNS notification actions are optional existing topic ARNs, not assumed to be active. AWS metrics endpoint is disabled in the public app; local Prometheus rules are for Compose.
- The task definition and ECS service use deployment circuit breaker rollback. That configuration has not been tested against a live AWS service here.

## Before any optional paid deployment

1. Have the user explicitly authorize an AWS lab budget and approved account/region. Check current AWS pricing for Fargate, ALB, public IPv4, log ingestion/retention and data transfer. These can incur charges even without traffic.
2. Confirm backend/state strategy (encrypted remote state, locking, access control and recovery for a shared real deployment). The repository deliberately does not configure a real state bucket or apply workflow.
3. Build and verify the image; push to an approved accessible registry, choose its immutable digest, and verify the execution-role pull permissions. Inspect source and scan image.
4. Run mock tests and review a real authenticated `terraform plan` with the approved variables and credentials. Never copy the example values unchanged or expose secrets in logs.
5. Obtain approval before applying, validate ALB readiness, confirm logs/alarms and use a documented teardown after the lab. Recheck billing and lingering resources rather than assuming cleanup succeeded.

AWS deployment, resource cost, alarm delivery and rollback are deliberately unverified.
