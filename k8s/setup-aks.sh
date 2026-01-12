# Set variables
RESOURCE_GROUP="video-sharing-rg"
CLUSTER_NAME="video-sharing-aks"
LOCATION="eastus"  # or your preferred Azure region
NODE_COUNT=3

# Create resource group
echo "Creating resource group..."
az group create --name $RESOURCE_GROUP --location $LOCATION

# Create AKS cluster with system node pool
echo "Creating AKS cluster with system node pool..."
az aks create \
    --resource-group $RESOURCE_GROUP \
    --name $CLUSTER_NAME \
    --node-count $NODE_COUNT \
    --enable-cluster-autoscaler \
    --min-count 3 \
    --max-count 5 \
    --enable-managed-identity \
    --network-plugin azure \
    --network-policy azure \
    --enable-addons monitoring \
    --generate-ssh-keys \
    --node-vm-size Standard_DS2_v2 \
    --zones 1 2 3

# Create node pool for stateful workloads (Redis, databases)
echo "Creating node pool for stateful workloads..."
az aks nodepool add \
    --resource-group $RESOURCE_GROUP \
    --cluster-name $CLUSTER_NAME \
    --name statefulpool \
    --node-count 2 \
    --node-taints "workload=stateful:NoSchedule" \
    --node-labels "workload=stateful" \
    --zones 1 2 \
    --mode User

# Create node pool for compute-intensive workloads
echo "Creating node pool for compute workloads..."
az aks nodepool add \
    --resource-group $RESOURCE_GROUP \
    --cluster-name $CLUSTER_NAME \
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
az aks get-credentials --resource-group $RESOURCE_GROUP --name $CLUSTER_NAME

# Verify cluster status
echo "Verifying cluster status..."
kubectl get nodes