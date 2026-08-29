#!/bin/sh
set -eu

namespace="video-sharing"

if [ "${RUN_PROBE_TEST:-}" != "yes" ]; then
    echo "This test isolates and restarts one catalog replica." >&2
    echo "Set RUN_PROBE_TEST=yes only on the intended test cluster." >&2
    exit 1
fi

pod=$(kubectl get pods -n "$namespace" -l app=video-catalog \
    -o jsonpath='{.items[0].metadata.name}')
case "$pod" in
    video-catalog-*) ;;
    *)
        echo "Refusing to continue: unexpected pod '$pod'." >&2
        exit 1
        ;;
esac

cleanup() {
    kubectl label pod -n "$namespace" "$pod" probe-test- >/dev/null 2>&1 || true
    kubectl delete -f k8s/tests/readiness-deny.yaml \
        --ignore-not-found >/dev/null 2>&1 || true
}
trap cleanup EXIT

kubectl apply -f k8s/tests/readiness-deny.yaml
kubectl label pod -n "$namespace" "$pod" probe-test=true --overwrite
# Existing Redis TCP connections survive a new NetworkPolicy. Reload Gunicorn's
# workers so the readiness request must establish a connection under the deny.
kubectl exec -n "$namespace" "$pod" -c video-catalog -- \
    python -c 'import os, signal; os.kill(1, signal.SIGHUP)'

attempt=0
ready="True"
while [ "$attempt" -lt 12 ]; do
    ready=$(kubectl get pod -n "$namespace" "$pod" \
        -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}')
    [ "$ready" = "False" ] && break
    attempt=$((attempt + 1))
    sleep 5
done

if [ "$ready" != "False" ]; then
    echo "Readiness test failed: isolated pod remained Ready." >&2
    exit 1
fi
echo "PASS: readiness removed the dependency-isolated pod from service."

kubectl label pod -n "$namespace" "$pod" probe-test-
attempt=0
while [ "$attempt" -lt 12 ]; do
    ready=$(kubectl get pod -n "$namespace" "$pod" \
        -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}')
    [ "$ready" = "True" ] && break
    attempt=$((attempt + 1))
    sleep 5
done
[ "$ready" = "True" ] || { echo "Pod did not become Ready again." >&2; exit 1; }

restarts_before=$(kubectl get pod -n "$namespace" "$pod" \
    -o jsonpath='{.status.containerStatuses[?(@.name=="video-catalog")].restartCount}')
# Freeze Gunicorn's master and worker while leaving them alive. The liveness
# probe must detect the HTTP timeout and make Kubernetes restart the container.
kubectl exec -n "$namespace" "$pod" -c video-catalog -- \
    python -c 'import os, signal; me=os.getpid(); targets=[int(p) for p in os.listdir("/proc") if p.isdigit() and int(p) != me]; [os.kill(p, signal.SIGSTOP) for p in sorted(targets, reverse=True)]'

attempt=0
restarts_after=$restarts_before
while [ "$attempt" -lt 36 ]; do
    restarts_after=$(kubectl get pod -n "$namespace" "$pod" \
        -o jsonpath='{.status.containerStatuses[?(@.name=="video-catalog")].restartCount}')
    [ "$restarts_after" -gt "$restarts_before" ] && break
    attempt=$((attempt + 1))
    sleep 5
done

if [ "$restarts_after" -le "$restarts_before" ]; then
    echo "Liveness test failed: restart count did not increase." >&2
    exit 1
fi
echo "PASS: container restart count increased from $restarts_before to $restarts_after."
kubectl get pods -n "$namespace" -l app=video-catalog -o wide
