#!/bin/bash
# Redis Operator and Redis Installation Script (Idempotent, Enhanced Style)

# --- Configuration ---
# Versions for Helm charts
REDIS_OPERATOR_CHART_VERSION='0.19.1'
REDIS_CHART_VERSION='0.16.5' # This is the Helm chart version for Redis itself.

# Namespace for Redis components
REDIS_NAMESPACE='redis'

# Secret configuration
REDIS_SECRET_NAME='redis-secret'
# WARNING: Storing plain passwords in scripts is not recommended for production.
# Consider using environment variables, a secrets manager, or prompting the user.
REDIS_PASSWORD='password'

# Helm repository details
HELM_REPO_NAME='ot-helm'
HELM_REPO_URL='https://ot-container-kit.github.io/helm-charts/'

# RedisInsight configuration
REDIS_INSIGHT_IMAGE='redislabs/redisinsight:2.66' # Specify desired RedisInsight image
REDIS_INSIGHT_REPLICAS=1                         # Number of RedisInsight replicas

# --- Script Start ---
echo "Starting Redis Operator and Redis installation/upgrade..."
echo "  Operator Chart Version: ${REDIS_OPERATOR_CHART_VERSION}"
echo "  Redis Chart Version: ${REDIS_CHART_VERSION}"
echo "  Namespace: ${REDIS_NAMESPACE}"
echo "  Helm Repo: ${HELM_REPO_NAME} (${HELM_REPO_URL})"

# 1. Create Namespace if it doesn't exist (Idempotent)
echo "--> Step 1: Ensuring namespace '${REDIS_NAMESPACE}' exists..."
kubectl apply -f - <<EOF
apiVersion: v1
kind: Namespace
metadata:
  # Ensure the namespace name is taken from the variable
  name: ${REDIS_NAMESPACE}
EOF
# Optional: Error check
if [ $? -ne 0 ]; then
  echo "Error: Failed to apply namespace '${REDIS_NAMESPACE}'. Exiting."
  exit 1
fi
echo "Namespace check/apply complete."
echo

# 2. Add Helm Repository (Idempotent in effect)
echo "--> Step 2: Adding/Updating Helm repository '${HELM_REPO_NAME}'..."
helm repo add ${HELM_REPO_NAME} ${HELM_REPO_URL}
# Always update repo to get the latest chart lists for the specified versions
helm repo update ${HELM_REPO_NAME}
# Optional: Error check (Combined check for add/update)
if [ $? -ne 0 ]; then
  echo "Error: Failed to add or update Helm repository '${HELM_REPO_NAME}'. Exiting."
  exit 1
fi
echo "Helm repository updated."
echo

# 3. Install/Upgrade Redis Operator (Idempotent)
echo "--> Step 3: Installing/Upgrading Redis Operator..."
helm upgrade redis-operator ${HELM_REPO_NAME}/redis-operator \
    --install \
    --namespace ${REDIS_NAMESPACE} \
    --version ${REDIS_OPERATOR_CHART_VERSION}
# Optional: Error check
if [ $? -ne 0 ]; then
  echo "Error: Failed to install/upgrade Redis Operator chart. Exiting."
  exit 1
fi
echo "Redis Operator installation/upgrade complete."
echo

# 4. Create/Update Redis Password Secret (Idempotent)
echo "--> Step 4: Creating/Updating Redis secret '${REDIS_SECRET_NAME}'..."
# Use 'kubectl apply' with heredoc for idempotency
kubectl apply -f - <<EOF
apiVersion: v1
kind: Secret
metadata:
  name: ${REDIS_SECRET_NAME}
  namespace: ${REDIS_NAMESPACE}
type: Opaque
stringData:
  # Ensure the key is 'password' as likely expected by the chart
  # and the value comes from the variable
  password: "${REDIS_PASSWORD}"
EOF
# Optional: Error check
if [ $? -ne 0 ]; then
  echo "Error: Failed to apply Redis secret '${REDIS_SECRET_NAME}'. Exiting."
  exit 1
fi
echo "Redis secret apply complete."
echo

# 5. Install/Upgrade Redis (Idempotent)
echo "--> Step 5: Installing/Upgrading Redis..."
helm upgrade redis ${HELM_REPO_NAME}/redis \
    --install \
    --namespace ${REDIS_NAMESPACE} \
    --version ${REDIS_CHART_VERSION}
    # Note: Add any necessary '--set key=value' or '--values values.yaml' arguments here
    # if the Redis chart requires specific configurations beyond the secret.
    # Example: --set redis.passwordSecret.name=${REDIS_SECRET_NAME}
    # Check the ot-helm/redis chart documentation for available options.
# Optional: Error check
if [ $? -ne 0 ]; then
  echo "Error: Failed to install/upgrade Redis chart. Exiting."
  exit 1
fi
echo "Redis installation/upgrade complete."
echo

# 6. Deploy/Update RedisInsight (Idempotent)
echo "--> Step 6: Deploying/Updating RedisInsight..."
# Use 'kubectl apply' with heredoc for idempotency.
# The '-n' flag ensures these resources are created in the correct namespace.
kubectl apply -n ${REDIS_NAMESPACE} -f - <<EOF
apiVersion: apps/v1
kind: Deployment
metadata:
  labels:
    app: redis-insight
  name: redis-insight
  # Namespace is applied via the '-n' flag on kubectl apply
spec:
  replicas: ${REDIS_INSIGHT_REPLICAS} # Using variable for replicas
  selector:
    matchLabels:
      app: redis-insight
  template:
    metadata:
      labels:
        app: redis-insight
    spec:
      containers:
        - image: ${REDIS_INSIGHT_IMAGE} # Using variable for image
          name: redis-insight
          ports:
            - containerPort: 5540
              name: redis-ui-port
---
apiVersion: v1
kind: Service
metadata:
  name: redis-insight
  # Namespace is applied via the '-n' flag on kubectl apply
spec:
  selector:
    app: redis-insight
  ports:
    - port: 5540
      targetPort: 5540
      protocol: TCP
      name: redis-ui-port
  # type: ClusterIP # Default type is ClusterIP, uncomment to be explicit or change if needed (e.g., LoadBalancer, NodePort)
EOF
# Optional: Error check
if [ $? -ne 0 ]; then
  echo "Error: Failed to apply RedisInsight manifests. Exiting."
  exit 1
fi
echo "RedisInsight deployment/update complete."
echo

# --- Script End ---
echo "-----------------------------------------------------"
echo "Redis Operator and Redis setup completed successfully!"
echo "-----------------------------------------------------"
