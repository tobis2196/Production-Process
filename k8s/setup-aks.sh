#!/bin/sh
set -eu

RESOURCE_GROUP=${RESOURCE_GROUP:-video-sharing-rg}
CLUSTER_NAME=${CLUSTER_NAME:-video-sharing-aks}
LOCATION=${LOCATION:-eastus}
NODE_COUNT=${NODE_COUNT:-3}

if [ -z "${ACR_NAME:-}" ]; then
    echo "Set ACR_NAME to a globally unique, lowercase registry name." >&2
    exit 1
fi

for command_name in az kubectl helm; do
    command -v "$command_name" >/dev/null 2>&1 || {
        echo "$command_name is required." >&2
        exit 1
    }
done

# Create resource group
echo "Creating resource group..."
az group create --name "$RESOURCE_GROUP" --location "$LOCATION"

echo "Creating Azure Container Registry..."
az acr create \
    --resource-group "$RESOURCE_GROUP" \
    --name "$ACR_NAME" \
    --sku Basic \
    --output none

# Create AKS cluster with system node pool
echo "Creating AKS cluster with system node pool..."
az aks create \
    --resource-group "$RESOURCE_GROUP" \
    --name "$CLUSTER_NAME" \
    --node-count "$NODE_COUNT" \
    --enable-cluster-autoscaler \
    --min-count 3 \
    --max-count 5 \
    --enable-managed-identity \
    --network-plugin azure \
    --network-policy azure \
    --enable-addons monitoring \
    --generate-ssh-keys \
    --node-vm-size Standard_DS2_v2 \
    --zones 1 2 3 \
    --attach-acr "$ACR_NAME"

# Create node pool for stateful workloads (Redis, databases)
echo "Creating node pool for stateful workloads..."
az aks nodepool add \
    --resource-group "$RESOURCE_GROUP" \
    --cluster-name "$CLUSTER_NAME" \
    --name statefulpool \
    --node-count 3 \
    --node-taints "workload=stateful:NoSchedule" \
    --node-labels "workload=stateful" \
    --zones 1 2 3 \
    --mode User

# Create node pool for compute-intensive workloads
echo "Creating node pool for compute workloads..."
az aks nodepool add \
    --resource-group "$RESOURCE_GROUP" \
    --cluster-name "$CLUSTER_NAME" \
    --name computepool \
    --node-count 2 \
    --node-taints "workload=compute:NoSchedule" \
    --node-labels "workload=compute" \
    --zones 1 2 \
    --mode User \
    --enable-cluster-autoscaler \
    --min-count 2 \
    --max-count 5

# Get credentials for kubectl
echo "Getting credentials..."
az aks get-credentials --resource-group "$RESOURCE_GROUP" --name "$CLUSTER_NAME"

# Verify cluster status
echo "Verifying cluster status..."
kubectl get nodes

echo "Installing the NGINX ingress controller..."
helm upgrade --install ingress-nginx ingress-nginx \
    --repo https://kubernetes.github.io/ingress-nginx \
    --namespace ingress-nginx \
    --create-namespace \
    --set controller.service.externalTrafficPolicy=Local \
    --wait \
    --timeout 5m

kubectl get service ingress-nginx-controller -n ingress-nginx
