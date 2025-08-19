#!/bin/bash
# KEDA Installation Script (Idempotent)

# --- Configuration ---
# KEDA Version
export KEDA_VERSION='2.9' # Specify the desired KEDA version

# Namespace for KEDA components
KEDA_NAMESPACE='keda'

# Helm repository details
HELM_REPO_NAME='kedacore'
HELM_REPO_URL='https://kedacore.github.io/charts'

# --- Script Start ---
echo "Starting KEDA installation/upgrade..."
echo "  Version: ${KEDA_VERSION}"
echo "  Namespace: ${KEDA_NAMESPACE}"
echo "  Helm Repo: ${HELM_REPO_NAME} (${HELM_REPO_URL})"

# 1. Create Namespace if it doesn't exist (Idempotent)
# Although Helm's --create-namespace can do this, applying it explicitly ensures
# the namespace exists beforehand, consistent with other scripts.
echo "--> Step 1: Ensuring namespace '${KEDA_NAMESPACE}' exists..."
kubectl apply -f - <<EOF
apiVersion: v1
kind: Namespace
metadata:
  name: ${KEDA_NAMESPACE}
EOF
# Optional: Error check
if [ $? -ne 0 ]; then
  echo "Error: Failed to apply namespace '${KEDA_NAMESPACE}'. Exiting."
  exit 1
fi
echo "Namespace check/apply complete."
echo

# 2. Add/Update KEDA Helm Repository (Idempotent in effect)
echo "--> Step 2: Adding/Updating Helm repository '${HELM_REPO_NAME}'..."
helm repo add ${HELM_REPO_NAME} ${HELM_REPO_URL}
# Always update repo to get the latest chart lists for the specified version
helm repo update ${HELM_REPO_NAME}
# Optional: Error check (Combined check for add/update)
if [ $? -ne 0 ]; then
  echo "Error: Failed to add or update Helm repository '${HELM_REPO_NAME}'. Exiting."
  exit 1
fi
echo "Helm repository updated."
echo

# 3. Install/Upgrade KEDA (Idempotent)
echo "--> Step 3: Installing/Upgrading KEDA..."
helm upgrade keda ${HELM_REPO_NAME}/keda \
    --install \
    --namespace ${KEDA_NAMESPACE} \
    --create-namespace \
    --version ${KEDA_VERSION}
    # Add any necessary --set key=value arguments here if needed
# Optional: Error check
if [ $? -ne 0 ]; then
  echo "Error: Failed to install/upgrade KEDA chart. Exiting."
  exit 1
fi
echo "KEDA installation/upgrade complete."
echo "NOTE: It may take a moment for KEDA pods (operator, metrics-server) to become ready."
echo "You can monitor progress with: kubectl get pods -n ${KEDA_NAMESPACE} --watch"
echo

# --- Script End ---
echo "-----------------------------------------------------"
echo "KEDA setup completed successfully!"
echo "-----------------------------------------------------"
