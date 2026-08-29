#!/bin/sh
set -eu

for command_name in kubectl openssl; do
    command -v "$command_name" >/dev/null 2>&1 || {
        echo "$command_name is required." >&2
        exit 1
    }
done

if [ -z "${REDIS_PASSWORD:-}" ] || [ -z "${SECRET_KEY:-}" ] || \
   [ -z "${GRAFANA_ADMIN_PASSWORD:-}" ] || [ -z "${KIBANA_USERNAME:-}" ] || \
   [ -z "${KIBANA_PASSWORD:-}" ]; then
    echo "Set Redis, application, Grafana and Kibana credentials first." >&2
    exit 1
fi

case "$KIBANA_USERNAME" in
    *:*)
        echo "KIBANA_USERNAME cannot contain a colon." >&2
        exit 1
        ;;
esac

kubectl create namespace video-sharing --dry-run=client -o yaml | kubectl apply -f -
kubectl create namespace logging --dry-run=client -o yaml | kubectl apply -f -

kubectl create secret generic redis-ha-secret \
    --namespace video-sharing \
    --from-literal=redis-password="$REDIS_PASSWORD" \
    --dry-run=client -o yaml | kubectl apply -f -

kubectl create secret generic application-secret \
    --namespace video-sharing \
    --from-literal=secret-key="$SECRET_KEY" \
    --dry-run=client -o yaml | kubectl apply -f -

kubectl create secret generic grafana-secret \
    --namespace video-sharing \
    --from-literal=admin-password="$GRAFANA_ADMIN_PASSWORD" \
    --dry-run=client -o yaml | kubectl apply -f -

kibana_password_hash=$(printf '%s\n' "$KIBANA_PASSWORD" | openssl passwd -apr1 -stdin)
kubectl create secret generic kibana-basic-auth \
    --namespace logging \
    --from-literal=auth="$KIBANA_USERNAME:$kibana_password_hash" \
    --dry-run=client -o yaml | kubectl apply -f -

echo "Kubernetes secrets created or updated without writing their values to Git."
