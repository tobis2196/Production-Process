#!/bin/sh
set -eu

if [ -z "${BASE_URL:-}" ]; then
    echo "Set BASE_URL to the public application URL." >&2
    exit 1
fi

correlation_id="logging-test-$(date -u +%Y%m%dT%H%M%SZ)"
result_file=${RESULT_FILE:-logging-verification-result.json}

kubectl rollout status statefulset/elasticsearch -n logging --timeout=5m
kubectl rollout status deployment/kibana -n logging --timeout=5m
kubectl rollout status daemonset/fluent-bit -n logging --timeout=5m
kubectl wait --for=condition=complete job/kibana-dashboard-provisioner \
    -n logging --timeout=5m

curl --fail --silent --show-error \
    -H "X-Correlation-ID: $correlation_id" \
    "$BASE_URL/login" >/dev/null

kubectl port-forward -n logging svc/elasticsearch 19200:9200 >/dev/null 2>&1 &
port_forward_pid=$!
cleanup() {
    kill "$port_forward_pid" >/dev/null 2>&1 || true
}
trap cleanup EXIT

attempt=0
until curl --fail --silent http://127.0.0.1:19200 >/dev/null 2>&1; do
    attempt=$((attempt + 1))
    [ "$attempt" -lt 20 ] || { echo "Elasticsearch port-forward failed." >&2; exit 1; }
    sleep 1
done

# Fluent Bit flushes every five seconds. Allow several flush cycles before
# querying by the exact transaction identifier.
sleep 15
curl --fail --silent --show-error --get \
    --data-urlencode "q=correlation_id:$correlation_id" \
    --data-urlencode "size=20" \
    http://127.0.0.1:19200/app-logs/_search > "$result_file"

if ! grep -q "$correlation_id" "$result_file"; then
    echo "No indexed event was found for $correlation_id." >&2
    exit 1
fi

echo "PASS: correlation ID $correlation_id was found in app-logs."
echo "Open /kibana/app/dashboards#/view/video-logging-dashboard to inspect it."
