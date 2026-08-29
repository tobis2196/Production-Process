# SRE service levels and outage management

## Purpose

The video-sharing application needs service levels that can be calculated from
Prometheus rather than subjective statements such as "the system is reliable".
An SLI is the measurement, an SLO is the internal target, and an SLA is the
weaker commitment communicated to users.

## Service level indicators and objectives

### Catalog availability

- **SLI:** successful catalog requests divided by all catalog requests. HTTP
  5xx responses are failures. HTTP 4xx responses are excluded from failures
  because the service correctly rejected invalid client input.
- **SLO:** at least 99.9% over a rolling 30-day window.
- **PromQL:**

```promql
1 - (
  sum(increase(video_catalog_requests_total{status=~"5.."}[30d]))
  /
  clamp_min(sum(increase(video_catalog_requests_total[30d])), 1)
)
```

At 99.9%, the monthly error budget is 0.1%, equivalent to approximately 43
minutes 50 seconds in a 30-day month if the service is continuously used.

### Catalog latency

- **SLI:** 95th percentile duration of catalog HTTP requests.
- **SLO:** p95 below 500 ms over each rolling 5-minute window for at least 99%
  of evaluated windows in 30 days.
- **PromQL:**

```promql
histogram_quantile(
  0.95,
  sum by (le) (rate(video_catalog_request_duration_seconds_bucket[5m]))
)
```

### Upload success

- **SLI:** successful completed uploads divided by all attempted upload
  operations. Validation failures are included because they represent an
  unsuccessful user journey, but the dashboard can break them out separately.
- **SLO:** at least 99% over 30 days when one or more uploads were attempted.
- **PromQL:**

```promql
sum(increase(upload_operations_total{status="success"}[30d]))
/
clamp_min(sum(increase(upload_operations_total[30d])), 1)
```

### Frontend availability

- **SLI:** non-5xx frontend responses divided by all frontend responses.
- **SLO:** at least 99.9% over 30 days.
- **PromQL:**

```promql
1 - (
  sum(increase(video_front_requests_total{status=~"5.."}[30d]))
  /
  clamp_min(sum(increase(video_front_requests_total[30d])), 1)
)
```

## Service level agreement

The proposed SLA is 99.5% monthly availability for the public browsing and
catalog functions. This is deliberately lower than the 99.9% internal SLO so
the team has time to respond before breaching the external commitment.

The availability calculation excludes announced maintenance, invalid client
requests, upstream internet failures outside the Azure boundary, and force
majeure. An academic/demo service would provide a written incident explanation
after a breach rather than financial compensation. A commercial version would
need separately agreed support hours and service credits.

## Error-budget policy

- More than 50% of the monthly budget remaining: normal feature work.
- Between 25% and 50% remaining: review reliability risks before releases.
- Less than 25% remaining: pause non-essential releases and prioritise the
  largest reliability cause.
- Budget exhausted: reliability work and incident actions take priority until
  the rolling window recovers.

Prometheus uses paired burn-rate windows. A critical alert requires both the
5-minute and 1-hour rates to exceed 14.4 times the allowed error rate. A warning
requires both the 30-minute and 6-hour rates to exceed six times the allowed
rate. Pairing windows avoids reacting to a single brief measurement spike.

## Outage procedure

1. **Detect and acknowledge:** Prometheus identifies an SLO or availability
   failure. The responder records the start time and acknowledges within five
   minutes for a critical incident.
2. **Triage:** check Grafana service health, request errors, latency, CPU/RAM,
   Redis role, pod restarts, recent deployments and correlated Kibana logs.
3. **Contain:** stop a faulty rollout, allow Kubernetes to replace failed pods,
   or initiate the documented Redis recovery procedure. Preserve logs and
   metrics before making broad changes.
4. **Communicate:** record impact, affected paths and the next update time. A
   critical incident is updated at least every 30 minutes.
5. **Recover and verify:** confirm probes, Prometheus targets, application
   transactions and SLO recording rules have recovered. Monitor for at least
   15 minutes before resolving.
6. **Review:** complete a blameless review within two working days and assign
   corrective actions with owners and target dates.

## Severity levels

- **SEV-1:** public application unavailable, data-loss risk, or no Redis
  primary. Immediate response.
- **SEV-2:** major function unavailable, sustained fast budget burn, or failure
  redundancy lost. Respond within 15 minutes.
- **SEV-3:** degraded performance, slow budget burn, or non-critical dashboard
  failure. Respond during support hours.

## Outage statistics to record

- Detection time, acknowledgement time, mitigation time and recovery time.
- MTTD (mean time to detect), MTTA (mean time to acknowledge) and MTTR (mean
  time to recover).
- Incident duration, affected requests/users and failed-request count.
- Availability achieved, error budget consumed and burn rate.
- Primary cause, contributing factors and whether a recent change was involved.
- Number of pod restarts, HPA replicas, Redis failover time and replica lag.
- Change failure rate, incident recurrence and corrective-action completion.
- MTBF (mean time between service-impacting failures) across multiple incidents.

Every report value must name its measurement window and source. A live AKS test
result must not be inferred from local Docker results.
