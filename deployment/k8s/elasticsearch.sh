#!/bin/bash
# Elasticsearch and Kibana Installation Script (Idempotent)

# --- Configuration ---
# Versions
export ES_VERSION="8.5.1" # Use the same version for ES and Kibana as per instructions

# Namespace
ES_NAMESPACE='elastic'

# Elasticsearch specific configuration
ES_REPLICAS=2
# WARNING: Hardcoding passwords is a security risk. Use secrets management in production.
ES_PASSWORD='elastic'
ES_STORAGE_SIZE='100Gi'
ES_STORAGE_CLASS='perfretain' # Matches the StorageClass defined below

# Helm repository details
HELM_REPO_NAME='elastic'
HELM_REPO_URL='https://helm.elastic.co'

# StorageClass configuration (from storage-class.yaml)
# Ensure parameters like 'availability' are correct for your environment.
STORAGE_CLASS_AVAILABILITY='melbourne-qh2-uom' # Example value, adjust if needed
STORAGE_CLASS_TYPE='performance'               # Example value, adjust if needed
STORAGE_CLASS_PROVISIONER='cinder.csi.openstack.org' # Example value, adjust if needed

# Kibana Ingress configuration (from kibana-values.yaml)
KIBANA_INGRESS_ENABLED=true
KIBANA_INGRESS_CLASSNAME="nginx" # Or your specific Ingress controller class
KIBANA_INGRESS_HOST="kibana-example.local" # Replace with your desired hostname
KIBANA_INGRESS_PATH="/"

# --- Script Start ---
echo "Starting Elasticsearch and Kibana installation/upgrade..."
echo "  Version: ${ES_VERSION}"
echo "  Namespace: ${ES_NAMESPACE}"
echo "  Elasticsearch Replicas: ${ES_REPLICAS}"
echo "  StorageClass: ${ES_STORAGE_CLASS}"
echo "  Helm Repo: ${HELM_REPO_NAME} (${HELM_REPO_URL})"

# 1. Apply StorageClass definition (Idempotent)
echo "--> Step 1: Applying StorageClass '${ES_STORAGE_CLASS}'..."
kubectl apply -f - <<EOF
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: ${ES_STORAGE_CLASS}
  annotations:
    # Set to "true" if this should be the default SC, "false" otherwise
    storageclass.kubernetes.io/is-default-class: "false"
parameters:
  # Adjust these parameters based on your OpenStack Cinder CSI driver configuration
  availability: ${STORAGE_CLASS_AVAILABILITY}
  type: ${STORAGE_CLASS_TYPE}
provisioner: ${STORAGE_CLASS_PROVISIONER}
reclaimPolicy: Retain # Or Delete, depending on your needs
allowVolumeExpansion: true # Often useful, optional
EOF
# Optional: Error check
if [ $? -ne 0 ]; then
  echo "Error: Failed to apply StorageClass '${ES_STORAGE_CLASS}'. Exiting."
  exit 1
fi
echo "StorageClass apply complete."
echo

# 2. Create Namespace if it doesn't exist (Idempotent)
echo "--> Step 2: Ensuring namespace '${ES_NAMESPACE}' exists..."
kubectl apply -f - <<EOF
apiVersion: v1
kind: Namespace
metadata:
  name: ${ES_NAMESPACE}
EOF
# Optional: Error check
if [ $? -ne 0 ]; then
  echo "Error: Failed to apply namespace '${ES_NAMESPACE}'. Exiting."
  exit 1
fi
echo "Namespace check/apply complete."
echo

# 3. Add/Update Elastic Helm Repository (Idempotent in effect)
echo "--> Step 3: Adding/Updating Helm repository '${HELM_REPO_NAME}'..."
helm repo add ${HELM_REPO_NAME} ${HELM_REPO_URL}
helm repo update ${HELM_REPO_NAME}
# Optional: Error check
if [ $? -ne 0 ]; then
  echo "Error: Failed to add or update Helm repository '${HELM_REPO_NAME}'. Exiting."
  exit 1
fi
echo "Helm repository updated."
echo

# 4. Install/Upgrade Elasticsearch (Idempotent)
echo "--> Step 4: Installing/Upgrading Elasticsearch..."
# WARNING: Passing passwords via --set is insecure. Consider Kubernetes secrets.
helm upgrade elasticsearch ${HELM_REPO_NAME}/elasticsearch \
    --install \
    --version=${ES_VERSION} \
    --namespace ${ES_NAMESPACE} \
    --create-namespace \
    --set replicas=${ES_REPLICAS} \
    --set secret.password="${ES_PASSWORD}" \
    --set volumeClaimTemplate.resources.requests.storage="${ES_STORAGE_SIZE}" \
    --set volumeClaimTemplate.storageClassName="${ES_STORAGE_CLASS}"
# Optional: Error check
if [ $? -ne 0 ]; then
  echo "Error: Failed to install/upgrade Elasticsearch chart. Exiting."
  exit 1
fi
echo "Elasticsearch installation/upgrade initiated."
echo "NOTE: It may take several minutes for Elasticsearch pods to become ready."
echo "You can monitor progress with: kubectl get pods -l app.kubernetes.io/name=elasticsearch -n ${ES_NAMESPACE} --watch"
echo

# 5. Install/Upgrade Kibana (Idempotent)
echo "--> Step 5: Installing/Upgrading Kibana..."

# --- Pre-cleanup for Kibana Helm Hooks ---
# Attempt to delete known leftover resources from previous failed Helm hook runs.
# --ignore-not-found=true prevents errors if the resource doesn't exist.
echo "--> Step 5a: Cleaning up potential leftover Kibana hook resources..."
kubectl delete configmap kibana-kibana-helm-scripts -n ${ES_NAMESPACE} --ignore-not-found=true
kubectl delete serviceaccount pre-install-kibana-kibana -n ${ES_NAMESPACE} --ignore-not-found=true
kubectl delete role pre-install-kibana-kibana -n ${ES_NAMESPACE} --ignore-not-found=true
kubectl delete rolebinding pre-install-kibana-kibana -n ${ES_NAMESPACE} --ignore-not-found=true
kubectl delete job pre-install-kibana-kibana -n ${ES_NAMESPACE} --ignore-not-found=true
kubectl delete secret kibana-kibana-es-token -n ${ES_NAMESPACE} --ignore-not-found=true
# Add any other resources here if more hook errors appear (e.g., secrets)
echo "Cleanup attempt complete."
# --- End Pre-cleanup ---

# Apply Kibana values using heredoc piped to helm -f -
helm upgrade kibana ${HELM_REPO_NAME}/kibana \
    --install \
    --version=${ES_VERSION} \
    --namespace ${ES_NAMESPACE} \
    -f - <<EOF
# Values equivalent to kibana-values.yaml
ingress:
  enabled: ${KIBANA_INGRESS_ENABLED}
  className: "${KIBANA_INGRESS_CLASSNAME}"
  pathtype: ImplementationSpecific # Or Prefix, Exact
  annotations: {}
  # Add any specific ingress annotations needed, e.g., for cert-manager:
  #   kubernetes.io/tls-acme: "true"
  #   cert-manager.io/cluster-issuer: "letsencrypt-prod" # Or your issuer name
  hosts:
    - host: ${KIBANA_INGRESS_HOST}
      paths:
        - path: ${KIBANA_INGRESS_PATH}
  # If using TLS:
  # tls:
  #  - secretName: kibana-tls-secret # Name of the secret containing TLS cert and key
  #    hosts:
  #      - ${KIBANA_INGRESS_HOST}

# Add other Kibana configurations here if needed
# Example: Connecting to Elasticsearch (usually handled automatically by the chart if in the same namespace)
# elasticsearchHosts: ["http://elasticsearch-master:9200"]
EOF
# Optional: Error check
if [ $? -ne 0 ]; then
  echo "Error: Failed to install/upgrade Kibana chart. Exiting."
  exit 1
fi
echo "Kibana installation/upgrade initiated."
echo "NOTE: It may take a few minutes for the Kibana pod to become ready."
echo "You can monitor progress with: kubectl get pods -l app.kubernetes.io/name=kibana -n ${ES_NAMESPACE} --watch"
echo "Check services with: kubectl get service -n ${ES_NAMESPACE}"
echo

# --- Script End ---
echo "-----------------------------------------------------"
echo "Elasticsearch and Kibana setup initiated successfully!"
echo "Remember to check pod and service status in the '${ES_NAMESPACE}' namespace."
echo "Access Kibana via its service or ingress (host: ${KIBANA_INGRESS_HOST})"
echo "-----------------------------------------------------"

