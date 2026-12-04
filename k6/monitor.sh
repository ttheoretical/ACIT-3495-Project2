#!/bin/bash

# Asking every 10s about the current condition and saves the information

NAMESPACE="${NAMESPACE:-default}"
RESULTS_DIR="${1:-results}"
INTERVAL=10

mkdir -p "$RESULTS_DIR"

echo "timestamp,current_replicas,desired_replicas,ready_replicas,cpu_percent" \
    > "$RESULTS_DIR/scaling.csv"

echo "timestamp,pod,cpu,memory" \
    > "$RESULTS_DIR/resources.csv"

echo "Starting Kubernetes monitoring..."

while true; do

    TIMESTAMP=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

    HPA=$(kubectl -n "$NAMESPACE" get hpa auth-service \
        -o jsonpath='{.status.currentReplicas},{.status.desiredReplicas},{.status.currentMetrics[0].resource.current.averageUtilization}')

    READY=$(kubectl -n "$NAMESPACE" get deployment auth-service \
        -o jsonpath='{.status.readyReplicas}')

    if [ -n "$HPA" ]; then
        IFS=',' read -r CURRENT DESIRED CPU <<< "$HPA"

        echo "$TIMESTAMP,$CURRENT,$DESIRED,$READY,$CPU" \
            >> "$RESULTS_DIR/scaling.csv"
    fi

    kubectl -n "$NAMESPACE" top pods \
        -l app=auth-service \
        --no-headers |
        while read -r POD CPU MEMORY; do
            echo "$TIMESTAMP,$POD,$CPU,$MEMORY" \
                >> "$RESULTS_DIR/resources.csv"
        done

    echo "Collected metrics at $TIMESTAMP"

    sleep "$INTERVAL"

done