#!/bin/bash

echo "[INIT] Starting port-forward for Redis, Fission Router, and Elasticsearch..."

# Start port-forward
kubectl port-forward svc/redis 6379:6379 -n redis > /tmp/redis.log 2>&1 &
REDIS_PID=$!
kubectl port-forward svc/router 9090:80 -n fission > /tmp/fission.log 2>&1 &
FISSION_PID=$!
kubectl port-forward svc/elasticsearch-master 9200:9200 -n elastic > /tmp/elasticsearch.log 2>&1 &
ES_PID=$!

# Wait for ports ready
function wait_for_port() {
    local port=$1
    local name=$2
    echo "[WAIT] Waiting for $name on port $port..."
    for i in {{1..15}}; do
        if nc -z localhost $port; then
            echo "[OK] $name is ready on port $port"
            return 0
        fi
        sleep 1
    done
    echo "[FAIL] $name did not become ready in time"
    return 1
}

wait_for_port 6379 "Redis" || exit 1
wait_for_port 9090 "Fission Router" || exit 1
wait_for_port 9200 "Elasticsearch" || exit 1

# Run pytest
echo "[TEST] Running pytest..."
pytest -v test/functions/

# Terminate port-forward after test.
echo "[CLEANUP] Killing port-forward processes..."
kill $REDIS_PID $FISSION_PID $ES_PID

echo "[DONE] All tests finished."
