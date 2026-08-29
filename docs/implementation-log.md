# Production Processes Implementation Log

This file records what changed, why it changed, and how it was tested. It will
be used as evidence when the final report is written.

## Report voice

- Use direct, straightforward explanations.
- Explain the practical reason for each change before technical detail.
- Keep sentences natural and avoid unnecessary jargon.
- Describe evidence honestly; do not claim a live test unless it was run.

## 2026-08-19 — Structured logging and transaction tracing

### Problems found

- The frontend used `print()` statements, including a dump of session data.
- The frontend did not initialise structured logging.
- Calls from the frontend and upload service to the catalog did not forward a
  correlation ID, so one transaction could not be followed across services.
- Request-completion messages used Flask's default logger instead of the JSON
  logger.
- The logger accessed Flask request state even when no request existed, which
  could break startup or background logging.
- Fluent Bit expected Docker JSON log files, but Kubernetes nodes use the CRI
  container log format.
- Fluent Bit searched for `upload-svc` log filenames while the Kubernetes
  workload is named `video-upload`.

### Changes made

- Standardised JSON logs with service, level, message, timestamp, route,
  method, correlation ID, status code, duration, and event-specific fields.
- Generate a correlation ID at the first service when one is not supplied.
- Return the correlation ID in the response header and forward it on outgoing
  HTTP calls.
- Replaced frontend debug prints with structured events and stopped logging
  the session contents.
- Disabled Flask debug mode in the updated production services.
- Updated Fluent Bit to parse CRI records first and application JSON second.
- Added Fluent Bit position databases so restarts do not reread every log.
- Added a Fluent Bit health check and corrected application log file matching.
- Documented the `app-logs*` Kibana data view and correlation-ID filter.

### Automated evidence

- Python compile check: passed.
- Structured logging tests: 3 passed.
  - Generated IDs are returned and propagated.
  - Incoming IDs are preserved and appear in every related event.
  - The JSON request event contains service, method, path, status, and duration.
  - Logging outside a Flask request works.
- Logging Kubernetes YAML syntax check: passed for all five manifest files.
- `git diff --check`: passed.

### Live evidence still required

- Deploy the updated service images and EFK manifests to a Kubernetes cluster.
- Make an upload/list request with a known `X-Correlation-ID`.
- Show matching frontend/upload and catalog records in Kibana.
- Capture screenshots and command output for the report.

## 2026-08-19 — Redis high availability audit and correction

### Problems found

- Applications used `redis-ha-master`, whose selector required a `role: master`
  label that no pod had.
- A Kubernetes Service cannot automatically change that label when Sentinel
  promotes another Redis pod.
- The existing failover test only cleared a client variable; it did not stop a
  primary or test Redis failover.
- Redis pod roles were based only on ordinal number, so a restarted pod 0 could
  initially disagree with a primary previously promoted by Sentinel.
- The three Redis pods were not forced onto separate nodes.
- An example Redis password was committed in the HA manifest.

### Changes made

- Added a small Redis connection factory that uses Sentinel in Kubernetes and
  retains a direct Redis option for local Docker Compose development.
- Updated catalog and session storage clients to use Sentinel's current
  `mymaster` primary.
- Removed the non-functional static master Service.
- Made Redis startup ask the remaining Sentinels for the current primary before
  selecting its role.
- Added hard pod anti-affinity, stateful-node selection and toleration.
- Increased the AKS stateful node pool to three nodes across three zones.
- Added a PodDisruptionBudget requiring two Redis pods to remain available.
- Removed the password Secret value from YAML and added an environment-based
  secret creation script.
- Added an opt-in real failover evidence script with strict pod-name checks.

### Automated evidence

- Redis connection selection tests: 3 passed.
- Combined logging and Redis unit tests: 6 passed.
- Updated Python compile check: passed.
- Redis and application Kubernetes YAML syntax checks: passed.
- Shell syntax checks for deployment scripts: passed.
- `git diff --check`: passed.

### Live evidence still required

- Build and deploy the updated images to AKS.
- Confirm all three Redis pods run on different nodes.
- Run `k8s/test-redis-failover.sh` on the intended test cluster.
- Save the original/new primary names, preserved value, recovery time, pod
  placement and screenshots for the report.

## 2026-08-19 — Multi-node workload and routing correction

### Problems found

- Frontend and comments had no Kubernetes Deployments or Services.
- Application code used Docker Compose DNS names that do not exist in the
  Kubernetes namespace.
- Five competing ingress files defined conflicting routes; one was malformed.
- `/videos` was used for both HTML pages and raw media.
- The comments implementation did not match the frontend API and referenced an
  undefined variable after a post.
- User accounts were held in each authentication pod's memory and passwords
  were stored in clear text.
- The shared video volume used node-local `hostPath`, so replicas on different
  AKS nodes would not see the same files.
- Stateless workloads were not assigned to or spread across compute nodes.

### Changes made

- Added two-replica frontend and comments workloads with Services and probes.
- Added compute-pool selection, tolerations and hostname spreading to every
  stateless application workload.
- Added disruption budgets for application services.
- Added CPU autoscaling for frontend and comments, complementing the existing
  catalog, upload and authentication HPAs.
- Replaced competing ingress definitions with one canonical route map.
- Assigned `/videos` to frontend pages and `/media` to raw files.
- Rebuilt comments as a small JSON API backed by Sentinel-managed Redis.
- Moved user records into Sentinel-managed Redis database 3 and hashed
  passwords using Werkzeug's password hashing functions.
- Replaced `hostPath` with dynamically provisioned Azure Files ZRS storage
  using `ReadWriteMany`.
- Added a root Kubernetes kustomization containing the canonical resources.
- Changed application image pulling from local-only `Never` to
  `IfNotPresent`, ready for Azure Container Registry.

### Automated evidence

- `kubectl kustomize k8s` rendered 32 resources successfully.
- All updated Python source compiled successfully.
- Combined unit tests: 6 passed.
- Deployment shell syntax checks: passed.
- `git diff --check`: passed.

### Live evidence still required

- Push versioned application images to Azure Container Registry and update the
  image names in the AKS deployment.
- Confirm baseline replicas are distributed across both compute nodes.
- Test login on alternating authentication pods to prove shared user storage.
- Upload through one pod and retrieve `/media` through another pod.
- Capture ingress, PVC, HPA, pod placement and recovery evidence.

## 2026-08-19 — Production containers and Azure image workflow

### Problems found

- Containers ran Flask's development server as root.
- Full Python images and whole-source copies produced unnecessarily large and
  poorly cached builds.
- Most Python packages were unpinned and unused development dependencies were
  installed in runtime images.
- The AKS setup did not create or attach a container registry and did not
  install the ingress controller required by the manifests.
- Kubernetes images used local names without a repeatable ACR publishing flow.

### Changes made

- Standardised all five services on `python:3.12.5-slim-bookworm`.
- Added a dedicated non-root `app` user and ownership-controlled copies.
- Replaced development servers with Gunicorn using one worker and four threads.
  Kubernetes replicas provide process scaling while one worker keeps the
  current Prometheus in-process counters accurate.
- Added image-level health checks, unbuffered output and bytecode suppression.
- Copied requirements before source code to improve Docker build caching.
- Added per-service `.dockerignore` files and removed test/development packages
  from runtime requirements.
- Pinned every direct runtime dependency.
- Added an ACR build, push, image update and rollout verification script using
  a required immutable `IMAGE_TAG` input.
- Extended AKS setup to create and attach ACR and install NGINX Ingress.
- Added a root `.gitignore` for generated Python and test evidence files.

### Automated evidence

- All five production Docker images built successfully.
- Every image returned HTTP 200 from its `/health` endpoint.
- Gunicorn `--check-config` passed for all five application module names.
- Runtime UID check returned `100`, confirming the image runs as non-root.
- Dockerfile structure, deployment shell syntax and `git diff --check` passed.

### Live evidence still required

- Create the Azure resources using a unique ACR name.
- Push images with a source-controlled version or commit-based tag.
- Record the ACR repositories and AKS rollout output.
- Replace the local `video-sharing.local` demonstration hostname with the
  selected Azure DNS name before final deployment.

## 2026-08-19 — Prometheus monitoring, Grafana and alerts

### Problems found

- Redis port 6379 was configured as a Prometheus metrics endpoint even though
  it serves the Redis protocol.
- Static service scrapes duplicated metrics already collected by pod discovery.
- Node scraping did not collect cAdvisor container CPU or memory statistics.
- Redis exporter monitored only pod 0 and became misleading after failover.
- Frontend exposed no Prometheus metrics.
- Grafana dashboard files were not provisioned automatically.
- Grafana contained a clear-text administrator password.
- Prometheus loaded no alert rules.

### Changes made

- Standardised application discovery on pod annotations with service, pod and
  namespace labels.
- Added authenticated kubelet and cAdvisor collection through the API proxy.
- Added kube-state-metrics for pod, restart, deployment and HPA state.
- Configured Redis exporter's multi-target endpoint for all three members.
- Added frontend request-count and latency metrics.
- Added seven availability, Redis, error-rate and resource alerts.
- Provisioned the Grafana datasource, dashboard provider and ten-panel overview
  dashboard automatically.
- Moved the Grafana password to a Secret and changed Grafana from NodePort to
  ingress-only access at `/grafana`.

### Automated evidence

- `promtool check config`: passed with one rule file.
- `promtool check rules`: passed with seven rules.
- Grafana dashboard JSON validation: passed with ten panels.
- Frontend `/metrics` returned HTTP 200 with the expected request counter.
- Full Kubernetes kustomization rendered 52 resources successfully.

### Live evidence still required

- Confirm every Prometheus target is up in AKS.
- Capture Grafana panels while idle and during a load test.
- Trigger a controlled alert and record its Pending/Firing/Resolved states.
- Record CPU, memory, transactions per minute and HPA replica changes during
  the same test window.

## 2026-08-19 — Load, autoscaling and probe test tooling

### Problems found

- The original load script sent a short burst to `/metrics`, which did not
  represent application traffic or sustain load long enough for an HPA.
- It recorded no throughput, latency, status codes, HPA changes or pod changes.
- The existing Redis failover unit test cleared a client variable rather than
  causing infrastructure failure.
- There was no repeatable evidence procedure for readiness or liveness probes.

### Changes made

- Added a dependency-free concurrent HTTP load generator with configurable
  duration, concurrency and application paths.
- Added JSON results containing request totals, successes/failures, requests
  per second, mean latency, p95 latency and status counts.
- Added an HPA orchestration script that records before, timed and after
  snapshots of HPA replicas and pod placement.
- Replaced the obsolete load wrapper with the new sustained test.
- Added an opt-in readiness test that denies Redis egress for one catalog pod
  and confirms it becomes NotReady while the other replica remains.
- Added an opt-in liveness test that freezes Gunicorn and confirms Kubernetes
  increases the container restart count.

### Automated evidence

- Load generator smoke test completed 3,809 successful requests in two seconds
  with zero failures against the production frontend image.
- Measured smoke-test throughput was 1,902.63 requests/second with 3.23 ms p95
  latency. These figures validate the tool only and are not AKS performance
  results.
- Load, HPA and probe shell syntax checks: passed.
- Readiness NetworkPolicy YAML validation: passed.

### Live evidence still required

- Run the five-minute test against AKS and retain the generated evidence.
- Show at least one HPA scale-up and later scale-down in the timeline/Grafana.
- Run the controlled readiness/liveness test and retain its output.
- Correlate request rate, CPU, memory, replica count and latency over the same
  Grafana time range.

## 2026-08-19 — SLIs, SLOs, SLA and outage management

### Changes made

- Defined catalog and frontend availability SLIs using non-5xx request ratios.
- Set a 99.9% 30-day availability SLO with a 0.1% error budget, approximately
  43 minutes 50 seconds per 30-day month.
- Defined a 500 ms catalog p95 latency SLO and 99% upload-success SLO.
- Proposed a weaker 99.5% public SLA with explicit exclusions.
- Added seven Prometheus SLI recording rules.
- Added fast/slow multi-window error-budget alerts plus latency and upload SLO
  alerts, bringing the total alert count to eleven.
- Added three live Grafana SLI panels, bringing the dashboard to 13 panels.
- Documented the error-budget policy, SEV-1/2/3 definitions, outage lifecycle,
  communication intervals and post-incident review process.
- Defined MTTD, MTTA, MTTR, MTBF, affected requests, budget burn, failover time,
  change failure rate and recurrence as outage statistics.

### Automated evidence

- Existing alert rule file: 7 rules passed `promtool`.
- SLO rule file: 11 recording/alert rules passed `promtool`.
- Dashboard JSON: 13 panels passed validation.
- Full Kubernetes configuration rendered successfully with both rule files.

### Live evidence still required

- Measure 30-day SLIs after sufficient production history exists.
- Demonstrate one test burn-rate or latency alert without affecting users.
- Calculate remaining error budget from captured AKS results.
- Complete a sample incident timeline using the controlled failure tests.

## 2026-08-19 — Elasticsearch, Fluent Bit and Kibana integration

### Problems found

- The logging manifests were not included in the canonical Azure deployment.
- Kibana required manual data-view and dashboard creation.
- Kibana and Elasticsearch were exposed through NodePorts.
- Kibana had no readiness/liveness checks or ingress authentication.
- Fluent Bit mounted a Docker container directory that AKS/containerd does not
  require.
- There was no end-to-end test proving an application correlation ID reached
  Elasticsearch.

### Changes made

- Added the logging namespace and EFK resources to the root kustomization.
- Kept Elasticsearch internal and changed Kibana to a ClusterIP behind ingress.
- Added basic authentication using a generated Kubernetes Secret; no password
  or hash is committed to Git.
- Added Elasticsearch and Kibana health probes and persistent managed storage.
- Added a Kibana provisioning Job and five saved objects: data view, three
  searches and the transaction/error/slow-request dashboard.
- Removed the obsolete Docker log-directory host mount from Fluent Bit.
- Added an end-to-end verification script that injects a unique correlation ID
  and queries Elasticsearch for the same transaction.
- Extended Azure deployment verification to wait for Elasticsearch, Kibana,
  Fluent Bit and the dashboard provisioning Job.

### Automated evidence

- All five NDJSON saved objects and their embedded JSON parsed successfully.
- Full Kubernetes deployment rendered 66 resources successfully.
- Logging, secret and deployment shell scripts passed syntax checks.
- `git diff --check` passed.

### Live evidence still required

- Confirm Fluent Bit is Ready on every AKS node.
- Run `k8s/logging/verify-logging.sh` and retain its Elasticsearch result.
- Open the provisioned Kibana dashboard and capture transaction, error and
  slow-request views.
- Filter one upload by correlation ID and show events from upload and catalog.

## 2026-08-19 — Application and Kubernetes security hardening

### Changes made

- Made all five application containers run as UID 100/GID 101 with no privilege
  escalation, all Linux capabilities dropped and RuntimeDefault seccomp.
- Made application root filesystems read-only and added a size-limited `/tmp`
  volume. The upload workload retains only its required persistent write path.
- Disabled automatic Kubernetes API token mounting for application pods.
- Added a default-deny ingress policy plus explicit rules for public ingress,
  catalog calls, Redis/Sentinel access, metric scraping and Grafana queries.
- Added response headers against MIME sniffing, framing and unnecessary browser
  permissions to every service using the shared logging middleware.
- Configured session cookies as HTTP-only and SameSite=Lax. The Secure flag is
  controlled by an environment variable because it must be enabled together
  with TLS, not on the current HTTP development endpoint.
- Documented the controls and why outbound traffic was not denied prematurely.

### Automated evidence

- Full Kubernetes configuration rendered successfully with six NetworkPolicy
  resources.
- Seven focused logging/Redis unit tests, Kubernetes rendering and whitespace
  validation passed. The older end-to-end tests require locally running service
  containers and are therefore reserved for the Compose/AKS test stage.

### Live evidence still required

- Confirm the AKS network plugin enforces NetworkPolicy and all pods become
  Ready after deployment.
- Verify public routes, internal catalog calls, Redis, Prometheus and Grafana.
- Attempt a blocked connection from an unrelated test pod and retain evidence.
- Configure ingress TLS, then set `SESSION_COOKIE_SECURE=true` on session-using
  deployments and verify login/comment sessions.

## 2026-08-19 — Obsolete configuration and credential cleanup

### Problems found

- Two unused Kubernetes trees described older single-instance Redis and catalog
  deployments, including a clear example password.
- A second root Redis/Sentinel setup and two Compose test files duplicated the
  canonical HA implementation and contained fixed test credentials.
- An old authentication source file contained a hard-coded Flask signing key.
- The active Compose file contained a fixed Grafana password, ran Redis without
  authentication and used an obsolete Compose version field.
- The project summary still told readers to deploy the removed base overlay.

### Changes made

- Removed the obsolete `k8s/base`, `k8s/redis`, root `redis-ha` configurations,
  duplicate HA Compose tests and old authentication implementation.
- Kept `k8s/redis-ha` as the single Redis/Sentinel source of truth.
- Made Flask signing keys, Redis authentication and the Grafana administrator
  password mandatory environment values in local Compose.
- Added a safe `.env.example`; real `.env` files remain ignored by Git.
- Removed application signing-key fallbacks and fixed the canonical deployment
  command in the project summary.

### Automated evidence

- Docker Compose configuration validation passed with supplied temporary
  validation values and no obsolete-format warning.
- Seven focused unit tests passed.
- The canonical 72-resource Kubernetes deployment rendered successfully.
- Repository whitespace validation passed.

### Live evidence still required

- Create a private local `.env` before running Docker Compose.
- Recreate the Compose stack and verify login, comments, Redis metrics and the
  Grafana login using the environment-provided credentials.

## 2026-08-19 — HTTPS, certificates and secure cookies

### Changes made

- Added a post-deployment TLS script that validates its hostname and email
  inputs and confirms the ingress load balancer has a public IP.
- Added a pinned cert-manager installation and Let's Encrypt production
  ClusterIssuer using the HTTP-01 NGINX solver.
- Configured separate TLS Secrets for application/Grafana and Kibana ingresses,
  because Kubernetes Secrets cannot be shared across namespaces.
- Enabled HTTP-to-HTTPS redirects after patching both ingress hosts.
- Made the workflow wait for both certificates before enabling Secure session
  cookies and restarting the three session-using applications.
- Added operator instructions and certificate verification commands.

### Automated evidence

- Shell syntax, Kubernetes rendering and repository whitespace checks passed.
- cert-manager v1.21.1 was selected from the current official installation
  documentation rather than using an unpinned latest release.

### Live evidence still required

- Create public DNS pointing the chosen hostname to the AKS ingress IP.
- Run `k8s/configure-tls.sh` with `DOMAIN` and `LETSENCRYPT_EMAIL`.
- Capture Ready status for both Certificate resources and the HTTPS redirects.
- Verify login/comment cookies include Secure, HttpOnly and SameSite=Lax.
- Capture Grafana and Kibana successfully loading through HTTPS.

## 2026-08-19 — Automated application test structure

### Problems found

- Existing tests were labelled as unit tests but made unguarded HTTP requests
  to containers, causing a normal local `pytest` run to fail.
- Authentication, uploads and comments were tested against obsolete JSON routes
  that no longer matched the application.
- Requests had no timeout and could leave the test run hanging.
- There was no single command or documented distinction between fast and live
  environment tests.

### Changes made

- Added a pytest configuration and an explicit `integration` marker.
- Made live tests opt-in with `RUN_INTEGRATION_TESTS=true`.
- Rewrote integration tests against the current form, session and comment APIs.
- Added checks for all health/readiness/metrics endpoints, structured correlation
  headers, browser security headers, catalog shape and invalid upload handling.
- Added full comment create/read and registration/shared-session transactions
  using unique test identifiers.
- Added five-second default HTTP timeouts and configurable service base URLs.
- Added a simple `run-tests.sh` entry point, pinned test dependencies and local/
  AKS evidence instructions.

### Automated evidence

- Default pytest collection passed seven fast tests and skipped the opt-in live
  module cleanly when no services were running.
- Test runner shell syntax and repository whitespace validation passed.

### Live evidence still required

- Repeat the integration suite against AKS service port-forwards.
- Capture the matching test correlation ID in Kibana.

### Local live result

- Built all five production application images and started the full Compose
  application, monitoring and logging stack.
- The first live run passed 18 of 19 tests and exposed a real cross-service
  session failure in the frontend.
- Root cause: Flask-Session stores binary serialized data, but the shared Redis
  client forced UTF-8 response decoding. The resulting `UnicodeDecodeError`
  caused authenticated frontend requests to return HTTP 500.
- Added a simple `decode_responses` option to the shared Redis factory. Session
  clients now use binary mode while catalog, user and comment data retain string
  decoding. Frontend metrics finalization was also made safe when an exception
  occurs before request middleware starts.
- Added a unit test for binary Redis session clients.
- The second live run passed all 19 integration tests; all eight focused unit
  tests also passed.
- All five application containers reported healthy. Grafana, Prometheus,
  Kibana and Elasticsearch responded successfully.
- Prometheus reported all seven Compose scrape jobs Up: its own server, five
  application services and Redis.
- Local Elasticsearch reported yellow because the single-node Compose setup
  cannot allocate a replica; all primary shards were active. The AKS manifest
  is the production evidence target.

## 2026-08-19 — Reproducible local dashboards

### Changes made

- Added file provisioning for the Grafana Prometheus datasource and shared
  13-panel overview dashboard.
- Adjusted the service-health expression so it works with both static Compose
  targets and Kubernetes-discovered targets.
- Added raw local Prometheus recording/alert rules, separate from the ConfigMap
  wrappers required by Kubernetes.
- Added a repeatable Compose job that waits for Kibana and imports the five
  saved logging objects with overwrite enabled.
- Documented which dashboard panels are local and which require Kubernetes.
- Rotated the running Grafana administrator away from the password retained in
  its old data volume, without deleting dashboard history or other data.

### Automated and live evidence

- Prometheus loaded two rule groups containing 12 recording/alert rules.
- All seven local scrape targets reported Up.
- Grafana API returned `Video Sharing Platform - Overview` in the
  `Video Sharing` folder with 13 panels.
- Kibana API returned `Video Sharing - Logs and Transactions`, and the import
  job exited successfully with status 0.
- Eight unit tests passed and Kubernetes continued to render successfully.

### Live evidence still required

- Capture screenshots of the Grafana application panels after generating load.
- Capture Kibana with real application records after the AKS Fluent Bit
  DaemonSet starts; Docker Desktop does not expose AKS-style CRI node logs.

## 2026-08-19 — Google Cloud deployment safety preparation

### Decision and verified state

- Google Kubernetes Engine was selected as the lecturer-approved cloud
  substitute; no claim will be made that the application ran in Azure.
- The Free Trial screenshot showed €263 remaining, €0 used and an expiry date
  of 18 November 2026.
- Read-only checks confirmed the selected project is active with billing linked.
- Kubernetes Engine and Artifact Registry APIs were still disabled, confirming
  that no GKE cluster or image repository had been created.

### Safety controls added

- Documented a temporary three-node zonal `e2-medium` plan and a conservative
  working estimate below US$0.20 per running hour.
- Chose one region for cluster/images to avoid cross-region transfer charges.
- Explicitly excluded paid image scanning and regional GKE.
- Added an exact-scope cleanup script for only `ttube-gke` and `ttube-images`.
- Cleanup refuses to run against an unexpected active project and requires the
  exact `CONFIRM_GKE_DELETE=delete-ttube-gke` confirmation value.
- Cluster creation remained unapproved while the GKE storage overlay was
  prepared and validated locally.

### GKE overlay prepared

- Replaced Azure Files with a dedicated Cloud Storage FUSE static volume,
  supporting ReadWriteMany access for upload, catalog and static NGINX pods.
- Added a least-privilege Kubernetes ServiceAccount for the three video-storage
  workloads and the required GKE FUSE sidecar annotations.
- Replaced the Elasticsearch Azure disk class with GKE `standard-rwo`; other
  stateful PVCs use GKE's default persistent disk provisioning.
- Removed Azure-specific node selectors and taints while retaining topology
  spreading and Redis required anti-affinity across three GKE nodes.
- Added a creation/deployment script guarded by the exact
  `CONFIRM_GCP_SPEND=create-ttube-gke` value and active-project validation.
- The script uses a zonal three-node cluster, 30 GiB node boot disks, Workload
  Identity, NetworkPolicy and the managed Cloud Storage FUSE CSI driver.
- Installed the local GKE authentication plugin and made the script discover
  its Google Cloud SDK path automatically.

### Local validation

- The GKE overlay rendered 73 Kubernetes resources with no Azure provisioner,
  `managed-csi` reference or Azure node selector.
- The creation guard exited before invoking Google Cloud when confirmation was
  absent. Shell syntax and repository whitespace checks passed.
- No Google Cloud API or billable resource was created during this work.

### First GKE creation attempt

- Google accepted the APIs, empty Artifact Registry repository and dedicated
  video bucket, but reported `GCE_STOCKOUT` for three `e2-medium` workers in
  `europe-west1-b`.
- Read-only inspection confirmed that the failed cluster created no VM
  instances. Its error-state cluster record was deleted before retrying.
- The scripts were moved to the nearby `europe-west1-c` zone without increasing
  node count, machine size or estimated hourly spend.
- Repository/bucket creation became safely idempotent so the same empty,
  dedicated resources can be reused rather than duplicated.

## 2026-08-20 — Live Google Kubernetes Engine deployment

### Cost-controlled environment

- Created `ttube-gke` as the approved zonal three-node GKE substitute in
  `europe-west1-c`; all three workers are `e2-medium` and reported `Ready`.
- Reused one dedicated Artifact Registry repository and one Cloud Storage
  bucket. No nodes were added and no machine was resized during diagnosis.
- Disabled GKE's duplicate managed logging and Managed Prometheus collectors
  with explicit permission. The assignment's own Fluent Bit, Prometheus,
  Grafana, Elasticsearch and Kibana stack remained enabled.
- Added the disable flags to the creation script to avoid unnecessary resource
  reservation and possible ingestion cost on future temporary runs.

### Deployment issues found and fixes

- Corrected misplaced probes/resources in the comments and frontend manifests,
  and restored the complete Elasticsearch volume claim template. Server-side
  dry-run accepted the corrected 73-resource render before it was applied.
- GKE reserves more than half of each small node's CPU. Added an isolated GKE
  demo override with small scheduling requests; production limits and base
  resource requests remain unchanged.
- Reduced the injected Cloud Storage FUSE sidecar request from 250m CPU/5 GiB
  ephemeral storage to 1m/1 GiB. This allowed two storage clients per node
  without changing the three-node budget.
- Pinned the five application images to the exact Artifact Registry tag
  `demo-20260820-125427`, preventing a later Kustomize apply from restoring
  unpullable local `latest` names.
- Granted the verified GKE node identity read-only access to only the dedicated
  image repository. Initial pulls had correctly failed with HTTP 403 rather
  than exposing credentials or granting write access.
- Added `fsGroup` ownership for Grafana, Prometheus and Elasticsearch persistent
  volumes. This fixed non-root write failures without running them as root.
- Added a five-minute Kibana startup probe because normal initialization took
  longer than its liveness delay. This prevented healthy startup from being
  repeatedly killed.
- Used GKE-only no-surge/Recreate rollout settings where tiny-node capacity or
  one RWO disk made two revisions impossible. Base production rollout settings
  were not weakened.
- Capped demo HPAs at four replicas, used a 500% CPU target and removed their
  scale-down delay because a 1m demo request makes normal utilization
  percentages artificially sensitive. The production HPAs retain their normal
  targets and maxima.

### Live deployment evidence

- All five application Deployments reached two ready replicas: comments,
  user-auth, video-catalog, video-front and video-upload.
- Replica placement covered all three workers. Each of the three Redis pods
  ran on a different worker with both Redis and Sentinel containers ready.
- Redis reported `3/3`, Elasticsearch `1/1`, all three Fluent Bit node agents
  `1/1`, Grafana `1/1`, Prometheus `1/1` and Kibana `1/1`.
- All Redis, Elasticsearch, Grafana and Prometheus persistent disk claims were
  `Bound`; the Cloud Storage FUSE video claim was `Bound` with ReadWriteMany.
- The NGINX ingress received public address `34.77.2.245`. A host-header request
  to `/health` returned `{"status":"healthy"}` and Grafana returned
  `database: ok` with version `10.2.2`.
- Kibana's internal status API reported `overall_status: available`; its public
  ingress correctly returned 401 when no Basic Auth credentials were supplied.
- A live Prometheus API query for `count(up)` succeeded and returned 22.
- The Kibana saved-object provisioner completed successfully after
  Elasticsearch and Kibana became available.

### Evidence still to capture before cleanup

- Browser screenshots of the application, Grafana and Kibana through the live
  load balancer.
- Final Google Cloud resource cleanup verification.

### HA, autoscaling and probe tests

- The first Redis failover test exposed that Sentinel returns pod IPs on GKE,
  while the evidence script expected DNS names. Redis had successfully promoted
  `redis-ha-2` and preserved the test value, but the script reported a false
  failure. The script now resolves either a DNS name or pod IP.
- The corrected guarded test deleted verified primary `redis-ha-2`. Sentinel
  promoted `redis-ha-0`, and `written-before-failover` was read successfully
  from the new primary. The deleted member recovered and rejoined automatically.
- Added optional Host-header support to the dependency-free load generator so
  it can address a host-based ingress through a public IP.
- A capped 90-second test with 20 clients completed 17,423 HTTP requests with
  zero failures: 193.18 requests/second, 103.43 ms mean and 210.12 ms p95.
- User-auth, video-front and video-upload each scaled from two to four replicas.
  New pods were scheduled across all three nodes. After traffic stopped, all
  five HPAs returned to their two-replica baseline.
- The original readiness test reused an existing Redis TCP connection, because
  NetworkPolicy does not close established connections. It now reloads Gunicorn
  workers after isolation so readiness must open a new connection.
- The hardened application image has no `kill` binary and GKE injects a sidecar,
  so the probe script now uses Python signals and selects restart counts by the
  `video-catalog` container name.
- The final guarded probe run passed. Readiness removed one dependency-isolated
  catalog replica from service, cleanup restored it, and liveness restarted its
  deliberately paused application container from restart count zero to one.
  The second replica remained ready, and the restarted replica recovered to
  `2/2`. No test NetworkPolicy or label remained afterward.

## 2026-08-20 — Basic application fixes

- Reused the existing Redis-backed Flask session in the upload service. This
  makes the logged-in username and Logout link visible on the upload page.
- Protected both upload routes with the existing login check. The uploader is
  now read from the server-side session instead of accepting `anonymous` or a
  username supplied by the browser.
- Kept the production-safe 500 MB limit and displayed it beside the file
  chooser. Added browser-side checking and a friendly server-side 413 page.
- Replaced the broken authentication-page logo request with the simple TTube
  text logo. Replaced missing thumbnail URLs with a native video preview.
- Added owner-only video deletion. The upload service checks the session user,
  the catalog removes the Redis record, and the upload service removes the
  corresponding file from provisioned storage. Other users receive HTTP 403.
- Built and deployed only the four affected application images. The first local
  build used the Mac's ARM architecture and GKE rejected it; rebuilding with
  `--platform linux/amd64` corrected the issue. All four deployments then
  completed with two ready replicas.
- Live verification registered a temporary user, displayed that username on
  the upload page, uploaded a tiny temporary MP4, showed its video preview and
  owner-only Delete button, then deleted it. The catalog entry disappeared and
  `/media/ttube-delete-check.mp4` returned 404. A non-owner delete attempt
  returned 403 and the other user's video still returned 200.
