#!/bin/sh
set -eu

PROJECT_ID=${PROJECT_ID:-project-5bb97ee0-c3ec-426b-8b2}
CLUSTER_NAME=${CLUSTER_NAME:-ttube-gke}
ZONE=${ZONE:-europe-west1-c}
REGION=${REGION:-europe-west1}
REPOSITORY=${REPOSITORY:-ttube-images}
BUCKET_NAME=${BUCKET_NAME:-project-5bb97ee0-c3ec-426b-8b2-ttube-videos}
IMAGE_TAG=${IMAGE_TAG:-demo-$(date -u +%Y%m%d-%H%M%S)}

if [ "${CONFIRM_GCP_SPEND:-}" != "create-ttube-gke" ]; then
    echo "Nothing was created. Set CONFIRM_GCP_SPEND=create-ttube-gke." >&2
    exit 1
fi

gcloud_sdk_root=$(gcloud info --format='value(installation.sdk_root)' 2>/dev/null)
if [ -z "$gcloud_sdk_root" ] || [ ! -d "$gcloud_sdk_root/bin" ]; then
    echo "Could not locate the Google Cloud CLI installation." >&2
    exit 1
fi
PATH="$gcloud_sdk_root/bin:$PATH"
export PATH

for variable_name in REDIS_PASSWORD SECRET_KEY GRAFANA_ADMIN_PASSWORD \
                     KIBANA_USERNAME KIBANA_PASSWORD; do
    eval "variable_value=\${$variable_name:-}"
    if [ -z "$variable_value" ]; then
        echo "Set $variable_name before deployment." >&2
        exit 1
    fi
done

for command_name in gcloud gke-gcloud-auth-plugin kubectl docker helm; do
    command -v "$command_name" >/dev/null 2>&1 || {
        echo "$command_name is required." >&2
        exit 1
    }
done

active_project=$(gcloud config get-value project 2>/dev/null)
if [ "$active_project" != "$PROJECT_ID" ]; then
    echo "Refusing creation: active project is '$active_project', expected '$PROJECT_ID'." >&2
    exit 1
fi

if gcloud container clusters describe "$CLUSTER_NAME" \
    --project "$PROJECT_ID" --zone "$ZONE" >/dev/null 2>&1; then
    echo "Refusing creation: cluster $CLUSTER_NAME already exists." >&2
    exit 1
fi

echo "Creating this temporary demonstration environment:"
echo "  project:    $PROJECT_ID"
echo "  cluster:    $CLUSTER_NAME ($ZONE)"
echo "  workers:    3 x e2-medium"
echo "  repository: $REPOSITORY ($REGION)"
echo "  bucket:     $BUCKET_NAME ($REGION)"
echo "  estimate:   under US\$0.20/hour; delete immediately after evidence"

gcloud services enable \
    container.googleapis.com \
    artifactregistry.googleapis.com \
    compute.googleapis.com \
    --project "$PROJECT_ID"

if gcloud artifacts repositories describe "$REPOSITORY" \
    --project "$PROJECT_ID" --location "$REGION" >/dev/null 2>&1; then
    echo "Reusing the empty assignment image repository."
else
    gcloud artifacts repositories create "$REPOSITORY" \
        --project "$PROJECT_ID" \
        --repository-format docker \
        --location "$REGION" \
        --description "Temporary TTube assignment images"
fi

if gcloud storage buckets describe "gs://$BUCKET_NAME" \
    --project "$PROJECT_ID" >/dev/null 2>&1; then
    echo "Reusing the dedicated assignment video bucket."
else
    gcloud storage buckets create "gs://$BUCKET_NAME" \
        --project "$PROJECT_ID" \
        --location "$REGION" \
        --uniform-bucket-level-access
fi

gcloud container clusters create "$CLUSTER_NAME" \
    --project "$PROJECT_ID" \
    --zone "$ZONE" \
    --release-channel regular \
    --machine-type e2-medium \
    --num-nodes 3 \
    --disk-type pd-balanced \
    --disk-size 30 \
    --workload-pool "$PROJECT_ID.svc.id.goog" \
    --addons GcsFuseCsiDriver,HttpLoadBalancing \
    --logging NONE \
    --monitoring NONE \
    --no-enable-managed-prometheus \
    --enable-network-policy \
    --enable-shielded-nodes \
    --no-enable-basic-auth

gcloud container clusters get-credentials "$CLUSTER_NAME" \
    --project "$PROJECT_ID" --zone "$ZONE"

project_number=$(gcloud projects describe "$PROJECT_ID" \
    --format='value(projectNumber)')
if [ -z "$project_number" ]; then
    echo "Could not resolve the project number." >&2
    exit 1
fi

# GKE's default node identity needs read-only access to the dedicated image repo.
node_service_account="$project_number-compute@developer.gserviceaccount.com"
gcloud artifacts repositories add-iam-policy-binding "$REPOSITORY" \
    --project "$PROJECT_ID" \
    --location "$REGION" \
    --member "serviceAccount:$node_service_account" \
    --role roles/artifactregistry.reader

storage_principal="principal://iam.googleapis.com/projects/$project_number/locations/global/workloadIdentityPools/$PROJECT_ID.svc.id.goog/subject/ns/video-sharing/sa/video-storage"
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET_NAME" \
    --member "$storage_principal" \
    --role roles/storage.objectUser

helm upgrade --install ingress-nginx ingress-nginx \
    --repo https://kubernetes.github.io/ingress-nginx \
    --namespace ingress-nginx \
    --create-namespace \
    --set controller.service.externalTrafficPolicy=Local \
    --wait --timeout 5m

gcloud auth configure-docker "$REGION-docker.pkg.dev" --quiet
image_prefix="$REGION-docker.pkg.dev/$PROJECT_ID/$REPOSITORY"

build_and_push() {
    image_name=$1
    build_context=$2
    full_image="$image_prefix/$image_name:$IMAGE_TAG"
    docker build --platform linux/amd64 --tag "$full_image" "$build_context"
    docker push "$full_image"
}

build_and_push video-catalog ./video-catalog-svc
build_and_push video-upload ./upload-svc
build_and_push user-auth ./user-auth-svc
build_and_push video-front ./video-front-svc
build_and_push comments ./comments-svc

REDIS_PASSWORD="$REDIS_PASSWORD" \
SECRET_KEY="$SECRET_KEY" \
GRAFANA_ADMIN_PASSWORD="$GRAFANA_ADMIN_PASSWORD" \
KIBANA_USERNAME="$KIBANA_USERNAME" \
KIBANA_PASSWORD="$KIBANA_PASSWORD" \
    ./k8s/create-secrets.sh

kubectl apply -k gke/overlay

kubectl set image deployment/video-catalog \
    video-catalog="$image_prefix/video-catalog:$IMAGE_TAG" -n video-sharing
kubectl set image deployment/video-upload \
    video-upload="$image_prefix/video-upload:$IMAGE_TAG" -n video-sharing
kubectl set image deployment/user-auth \
    user-auth="$image_prefix/user-auth:$IMAGE_TAG" -n video-sharing
kubectl set image deployment/video-front \
    video-front="$image_prefix/video-front:$IMAGE_TAG" -n video-sharing
kubectl set image deployment/comments \
    comments="$image_prefix/comments:$IMAGE_TAG" -n video-sharing

echo "GKE deployment submitted. Keep this terminal open for verification."
echo "Cleanup command:"
echo "CONFIRM_GKE_DELETE=delete-ttube-gke ./gke/cleanup.sh"
