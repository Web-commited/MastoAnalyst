#!/bin/bash
# Fission Installation Script (Idempotent)
# Based on the provided Redis script structure and Fission commands.

# --- Configuration ---
# Set the version for Fission components
export FISSION_VERSION='1.21.0'

# Set the namespace where Fission will be installed
FISSION_NAMESPACE='fission'

# Set Helm chart values
# Change 'perfretain' to your desired StorageClass if needed, or remove if using default.
# Use 'LoadBalancer' or 'NodePort' if 'ClusterIP' is not suitable for your environment.
ROUTER_SERVICE_TYPE='ClusterIP'
PERSISTENCE_STORAGE_CLASS='perfretain'


# --- Script Start ---
echo "Starting Fission installation/upgrade..."
echo "  Version: ${FISSION_VERSION}"
echo "  Namespace: ${FISSION_NAMESPACE}"

# 1. Create Namespace if it doesn't exist (Idempotent)
# Although Helm's --create-namespace can do this, applying it explicitly ensures
# the namespace exists before applying CRDs, similar to the Redis script.
echo "Ensuring namespace '${FISSION_NAMESPACE}' exists..."
kubectl apply -f - <<EOF
apiVersion: v1
kind: Namespace
metadata:
  name: ${FISSION_NAMESPACE}
EOF

# 2. Apply Fission Custom Resource Definitions (CRDs) (Idempotent)
# Using 'kubectl apply -k' makes this step idempotent.
echo "Applying Fission CRDs for version v${FISSION_VERSION}..."
kubectl apply --server-side -k "github.com/fission/fission/crds/v1?ref=v${FISSION_VERSION}"
# Error check (optional but recommended)
if [ $? -ne 0 ]; then
  echo "Error applying Fission CRDs. Exiting."
  exit 1
fi

# 3. Add Fission Helm Repository
echo "Adding Fission Helm repository..."
helm repo add fission-charts "https://fission.github.io/fission-charts/"
helm repo update
# Error check (optional)
if [ $? -ne 0 ]; then
  echo "Error adding or updating Fission Helm repository. Exiting."
  exit 1
fi

# 4. Install/Upgrade Fission using Helm (Idempotent)
# 'helm upgrade --install' will install if not present, or upgrade if it exists.
echo "Installing/Upgrading Fission via Helm..."
helm upgrade fission fission-charts/fission-all \
  --install \
  --version "v${FISSION_VERSION}" \
  --namespace "${FISSION_NAMESPACE}" \
  --create-namespace \
  --set routerServiceType="${ROUTER_SERVICE_TYPE}" \
  --set persistence.storageClass="${PERSISTENCE_STORAGE_CLASS}" \
  --set mqt_keda.enabled=true

# Error check (optional)
if [ $? -ne 0 ]; then
  echo "Error installing/upgrading Fission via Helm. Exiting."
  exit 1
fi

echo "-----------------------------------------------------"
echo "Fission installation/upgrade completed successfully!"
echo "-----------------------------------------------------"
