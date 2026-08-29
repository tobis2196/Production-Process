#!/bin/sh
set -eu

required_variables="ACR_NAME RESOURCE_GROUP CLUSTER_NAME IMAGE_TAG"
for variable_name in $required_variables; do
    eval "variable_value=\${$variable_name:-}"
    if [ -z "$variable_value" ]; then
        echo "Set $variable_name before running this script." >&2
        exit 1
    fi
done

case "$IMAGE_TAG" in
    *[!a-zA-Z0-9._-]*)
        echo "IMAGE_TAG contains unsupported characters." >&2
        exit 1
        ;;
esac

for command_name in az docker kubectl; do
    command -v "$command_name" >/dev/null 2>&1 || {
        echo "$command_name is required." >&2
        exit 1
    }
done

login_server=$(az acr show \
    --name "$ACR_NAME" \
    --resource-group "$RESOURCE_GROUP" \
    --query loginServer \
    --output tsv)

if [ -z "$login_server" ]; then
    echo "Could not resolve the ACR login server." >&2
    exit 1
fi

az aks get-credentials \
    --resource-group "$RESOURCE_GROUP" \
    --name "$CLUSTER_NAME" \
    --overwrite-existing
az aks update \
    --resource-group "$RESOURCE_GROUP" \
    --name "$CLUSTER_NAME" \
    --attach-acr "$ACR_NAME" \
    --output none
az acr login --name "$ACR_NAME"

build_and_push() {
    image_name=$1
    build_context=$2
    full_image="$login_server/$image_name:$IMAGE_TAG"
    docker build --platform linux/amd64 --tag "$full_image" "$build_context"
    docker push "$full_image"
}

build_and_push video-catalog ./video-catalog-svc
build_and_push video-upload ./upload-svc
build_and_push user-auth ./user-auth-svc
build_and_push video-front ./video-front-svc
build_and_push comments ./comments-svc

kubectl get secret redis-ha-secret -n video-sharing >/dev/null
kubectl get secret application-secret -n video-sharing >/dev/null
kubectl get secret grafana-secret -n video-sharing >/dev/null
kubectl get secret kibana-basic-auth -n logging >/dev/null
kubectl apply -k k8s

kubectl set image deployment/video-catalog \
    video-catalog="$login_server/video-catalog:$IMAGE_TAG" -n video-sharing
kubectl set image deployment/video-upload \
    video-upload="$login_server/video-upload:$IMAGE_TAG" -n video-sharing
kubectl set image deployment/user-auth \
    user-auth="$login_server/user-auth:$IMAGE_TAG" -n video-sharing
kubectl set image deployment/video-front \
    video-front="$login_server/video-front:$IMAGE_TAG" -n video-sharing
kubectl set image deployment/comments \
    comments="$login_server/comments:$IMAGE_TAG" -n video-sharing

kubectl rollout restart deployment/prometheus deployment/grafana \
    --namespace video-sharing

for deployment_name in video-catalog video-upload user-auth video-front comments \
                       static-nginx prometheus grafana redis-exporter kube-state-metrics; do
    kubectl rollout status deployment/"$deployment_name" \
        --namespace video-sharing \
        --timeout=5m
done

kubectl rollout status statefulset/redis-ha \
    --namespace video-sharing \
    --timeout=5m

kubectl rollout status statefulset/elasticsearch \
    --namespace logging \
    --timeout=5m
kubectl rollout status deployment/kibana \
    --namespace logging \
    --timeout=5m
kubectl rollout status daemonset/fluent-bit \
    --namespace logging \
    --timeout=5m
kubectl wait --for=condition=complete job/kibana-dashboard-provisioner \
    --namespace logging \
    --timeout=5m

echo "Deployment complete with image tag $IMAGE_TAG."
kubectl get pods -n video-sharing -o wide
