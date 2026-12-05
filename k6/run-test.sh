#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
NAMESPACE="${NAMESPACE:-default}"
POD_NAME="k6-load-test"
QUICK_TEST="${QUICK_TEST:-false}"
TEST_ID=$(date -u +"%Y%m%d-%H%M%S")
RESULTS_DIR="$SCRIPT_DIR/results/$TEST_ID"

export NAMESPACE

MONITOR_PID=""

cleanup() {
    if [ -n "$MONITOR_PID" ]; then
        kill "$MONITOR_PID" 2>/dev/null || true
        wait "$MONITOR_PID" 2>/dev/null || true
    fi
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Check Kubernetes access
echo "Checking Kubernetes access..."

if ! kubectl -n "$NAMESPACE" top pods -l app=auth-service; then
    echo "WARNING: Detailed pod metrics unavailable."
    echo "Continuing with HPA metrics."
fi

kubectl -n "$NAMESPACE" get deployment auth-service
kubectl -n "$NAMESPACE" get service auth-service
kubectl -n "$NAMESPACE" top pods -l app=auth-service

# Check for an existing test pod
EXISTING_POD=$(kubectl -n "$NAMESPACE" get pod "$POD_NAME" \
    --ignore-not-found -o name)

if [ -n "$EXISTING_POD" ]; then
    echo "ERROR: A k6 test pod already exists."
    echo "Check its status before starting another test."
    exit 1
fi

mkdir -p "$RESULTS_DIR"

# Create or update ConfigMap
echo "Updating k6 ConfigMap..."

kubectl -n "$NAMESPACE" create configmap k6-script \
    --from-file=scaling.js="$SCRIPT_DIR/scaling.js" \
    --dry-run=client -o yaml |
    kubectl -n "$NAMESPACE" apply -f -

# Save test configuration
cp "$SCRIPT_DIR/scaling.js" "$RESULTS_DIR/"
cp "$SCRIPT_DIR/k6-load-test.yaml" "$RESULTS_DIR/"

kubectl -n "$NAMESPACE" get hpa auth-service -o yaml \
    > "$RESULTS_DIR/hpa-config.yaml"

# Start monitoring
echo "Starting monitoring..."

bash "$SCRIPT_DIR/monitor.sh" "$RESULTS_DIR" \
    > "$RESULTS_DIR/monitor.log" 2>&1 &

MONITOR_PID=$!

sleep 30

if ! kill -0 "$MONITOR_PID" 2>/dev/null; then
    echo "ERROR: Monitoring stopped unexpectedly."
    exit 1
fi

# Start k6 pod
echo "Starting k6 load test..."

kubectl -n "$NAMESPACE" create \
    --dry-run=client \
    -f "$SCRIPT_DIR/k6-load-test.yaml" \
    -o yaml |
    kubectl set env --local -f - \
        QUICK_TEST="$QUICK_TEST" -o yaml |
    kubectl -n "$NAMESPACE" create -f -

kubectl -n "$NAMESPACE" wait \
    --for=condition=Ready \
    "pod/$POD_NAME" \
    --timeout=180s

# Wait for test completion
echo "Waiting for test completion..."

DEADLINE=$((SECONDS + 1800))

until kubectl -n "$NAMESPACE" exec "$POD_NAME" \
    -- test -s /results/exit-code.txt 2>/dev/null
do
    if [ "$SECONDS" -ge "$DEADLINE" ]; then
        echo "ERROR: Load test timed out."
        echo "Pod retained for troubleshooting."
        exit 1
    fi

    sleep 10
done

# Download results
echo "Downloading test results..."

for FILE in k6-results.json k6-summary.txt exit-code.txt
do
    kubectl -n "$NAMESPACE" exec "$POD_NAME" \
        -- cat "/results/$FILE" \
        > "$RESULTS_DIR/$FILE"
done

# Additional monitoring after load test
echo "Monitoring post-test recovery..."
sleep 60

# Cleanup
echo "Removing test pod..."

kubectl -n "$NAMESPACE" delete pod "$POD_NAME"

echo "Load test finished."
echo "Results saved in: $RESULTS_DIR"

K6_EXIT_CODE=$(cat "$RESULTS_DIR/exit-code.txt")

echo "k6 exit code: $K6_EXIT_CODE"

exit "$K6_EXIT_CODE"