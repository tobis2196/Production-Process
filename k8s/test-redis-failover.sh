#!/bin/sh
set -eu

namespace="video-sharing"
sentinel_pod="redis-ha-0"
test_value="written-before-failover"

resolve_master_pod() {
    master_address=$1
    address_name=${master_address%%.*}

    case "$address_name" in
        redis-ha-0|redis-ha-1|redis-ha-2)
            echo "$address_name"
            return
            ;;
    esac

    # Sentinel can return a pod IP instead of its DNS name on GKE.
    kubectl get pods -n "$namespace" -l app=redis-ha \
        -o custom-columns='NAME:.metadata.name,IP:.status.podIP' --no-headers | \
        awk -v address="$master_address" '$2 == address { print $1; exit }'
}

if [ "${RUN_REDIS_FAILOVER_TEST:-}" != "yes" ]; then
    echo "This test deletes the current Redis primary pod." >&2
    echo "Set RUN_REDIS_FAILOVER_TEST=yes only on the intended test cluster." >&2
    exit 1
fi

master_host=$(kubectl exec -n "$namespace" "$sentinel_pod" -c sentinel -- \
    redis-cli -p 26379 --raw SENTINEL get-master-addr-by-name mymaster | sed -n '1p')
master_pod=$(resolve_master_pod "$master_host")

case "$master_pod" in
    redis-ha-0|redis-ha-1|redis-ha-2) ;;
    *)
        echo "Refusing to continue: unexpected primary '$master_host'." >&2
        exit 1
        ;;
esac

if [ "$master_pod" = "redis-ha-0" ]; then
    sentinel_pod="redis-ha-1"
fi

kubectl get pod -n "$namespace" "$master_pod" -o name
kubectl exec -n "$namespace" "$master_pod" -c redis -- sh -c \
    'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli set ha-test-key written-before-failover'

echo "Primary before failure: $master_pod"
kubectl delete pod -n "$namespace" "$master_pod" --wait=false

new_master_pod=""
attempt=0
while [ "$attempt" -lt 30 ]; do
    new_master_host=$(kubectl exec -n "$namespace" "$sentinel_pod" -c sentinel -- \
        redis-cli -p 26379 --raw SENTINEL get-master-addr-by-name mymaster 2>/dev/null | sed -n '1p' || true)
    candidate=$(resolve_master_pod "$new_master_host")
    if [ -n "$candidate" ] && [ "$candidate" != "$master_pod" ]; then
        new_master_pod=$candidate
        break
    fi
    attempt=$((attempt + 1))
    sleep 2
done

case "$new_master_pod" in
    redis-ha-0|redis-ha-1|redis-ha-2) ;;
    *)
        echo "Failover was not observed within 60 seconds." >&2
        exit 1
        ;;
esac

actual_value=$(kubectl exec -n "$namespace" "$new_master_pod" -c redis -- sh -c \
    'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli get ha-test-key')

if [ "$actual_value" != "$test_value" ]; then
    echo "Failover occurred but the test value was not preserved." >&2
    exit 1
fi

echo "Primary after failure: $new_master_pod"
echo "PASS: Sentinel promoted a different pod and preserved the test value."
