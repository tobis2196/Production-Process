#!/bin/sh
set -eu

if [ -z "${BASE_URL:-}" ]; then
    echo "Set BASE_URL to the public application URL." >&2
    exit 1
fi

duration=${DURATION_SECONDS:-300}
concurrency=${CONCURRENCY:-40}
evidence_directory=${EVIDENCE_DIRECTORY:-test-evidence}

case "$duration:$concurrency" in
    *[!0-9:]*)
        echo "DURATION_SECONDS and CONCURRENCY must be positive integers." >&2
        exit 1
        ;;
esac

mkdir -p "$evidence_directory"
kubectl get hpa -n video-sharing > "$evidence_directory/hpa-before.txt"
kubectl get pods -n video-sharing -o wide > "$evidence_directory/pods-before.txt"

python3 tests/load_test.py \
    --base-url "$BASE_URL" \
    --host-header "${LOAD_HOST:-}" \
    --duration "$duration" \
    --concurrency "$concurrency" \
    --output "$evidence_directory/load-test-result.json" &
load_pid=$!

while kill -0 "$load_pid" 2>/dev/null; do
    date -u '+%Y-%m-%dT%H:%M:%SZ'
    kubectl get hpa -n video-sharing
    kubectl get pods -n video-sharing \
        -l 'app in (video-front,user-auth,video-upload)' \
        -o custom-columns='NAME:.metadata.name,READY:.status.containerStatuses[0].ready,NODE:.spec.nodeName'
    sleep 15
done > "$evidence_directory/hpa-timeline.txt"

wait "$load_pid"
kubectl get hpa -n video-sharing > "$evidence_directory/hpa-after.txt"
kubectl get pods -n video-sharing -o wide > "$evidence_directory/pods-after.txt"

echo "PASS: load and HPA evidence saved in $evidence_directory"
