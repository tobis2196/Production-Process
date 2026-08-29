#!/bin/sh
set -eu

PROJECT_ID=${PROJECT_ID:-project-5bb97ee0-c3ec-426b-8b2}
CLUSTER_NAME=${CLUSTER_NAME:-ttube-gke}
ZONE=${ZONE:-europe-west1-c}
REGION=${REGION:-europe-west1}
REPOSITORY=${REPOSITORY:-ttube-images}
BUCKET_NAME=${BUCKET_NAME:-project-5bb97ee0-c3ec-426b-8b2-ttube-videos}

if [ "${CONFIRM_GKE_DELETE:-}" != "delete-ttube-gke" ]; then
    echo "Cleanup has not run. Set CONFIRM_GKE_DELETE=delete-ttube-gke." >&2
    exit 1
fi

active_project=$(gcloud config get-value project 2>/dev/null)
if [ "$active_project" != "$PROJECT_ID" ]; then
    echo "Refusing cleanup: active project is '$active_project', expected '$PROJECT_ID'." >&2
    exit 1
fi

echo "Deleting only these temporary assignment resources:"
echo "  cluster:    $CLUSTER_NAME ($ZONE)"
echo "  repository: $REPOSITORY ($REGION)"
echo "  bucket:     $BUCKET_NAME ($REGION)"

if gcloud container clusters describe "$CLUSTER_NAME" \
    --project "$PROJECT_ID" --zone "$ZONE" >/dev/null 2>&1; then
    gcloud container clusters delete "$CLUSTER_NAME" \
        --project "$PROJECT_ID" --zone "$ZONE" --quiet
else
    echo "Cluster is already absent."
fi

if gcloud artifacts repositories describe "$REPOSITORY" \
    --project "$PROJECT_ID" --location "$REGION" >/dev/null 2>&1; then
    gcloud artifacts repositories delete "$REPOSITORY" \
        --project "$PROJECT_ID" --location "$REGION" --quiet
else
    echo "Artifact repository is already absent."
fi

if gcloud storage buckets describe "gs://$BUCKET_NAME" \
    --project "$PROJECT_ID" >/dev/null 2>&1; then
    gcloud storage rm --recursive "gs://$BUCKET_NAME"
else
    echo "Video bucket is already absent."
fi

echo "Cleanup complete. Confirm the billing/resource pages before ending the session."
