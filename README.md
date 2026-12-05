# ACIT 3495 Project 2: Microservices on Kubernetes

This project deploys the Project 1 microservices to Kubernetes on Amazon EKS. The repository contains the Kubernetes manifests, autoscaling configuration, k6 load-testing tools, and project evidence.

## Architecture

```mermaid
flowchart LR
    User --> EnterLB["AWS LoadBalancer<br/>Enter Data"]
    User --> ResultsLB["AWS LoadBalancer<br/>Show Results"]

    EnterLB --> Enter["Enter Data"]
    ResultsLB --> Results["Show Results"]

    Enter --> Auth["Authentication Service"]
    Enter --> MySQL[("MySQL")]
    Analytics["Analytics Service"] --> MySQL
    Analytics --> Mongo[("MongoDB")]
    Results --> Mongo

    MySQL --> MySQLStorage["MySQL PV / PVC"]
    Mongo --> MongoStorage["MongoDB PV / PVC"]
```

Enter Data authenticates users and stores grades in MySQL. Analytics reads the grades, calculates statistics, and saves them in MongoDB. Show Results reads and displays those statistics.


## Repository contents

| Path | Contents |
|---|---|
| [`k8s/`](k8s/) | Deployments, Services, PVs, PVCs, HPA, and metrics-reader RBAC |
| [`k6/`](k6/) | k6 scripts, test manifests, monitoring, analysis, and saved metrics |
| [`partB/`](partB/) | Before-and-after screenshots for the autoscaling demonstration |
| [`project2-evidence/`](project2-evidence/) | k6 summaries, scaling samples, and additional screenshots |

## Requirements

- AWS CLI configured with access to the `project2` EKS cluster
- `kubectl`
- Python 3 and `pip` for generating charts
- Access to the container images specified in the Kubernetes manifests
- The `project2` EKS cluster in `us-west-2`
- An `app-secrets` Kubernetes Secret in the `default` namespace

## Configure credentials

The application and k6 test read credentials from the Kubernetes Secret `app-secrets`. Keep the local `.app-secrets.env` file private and out of Git.

To create or update the Secret from that file:

```bash
kubectl create secret generic app-secrets \
  --from-env-file=.app-secrets.env \
  --dry-run=client -o yaml |
  kubectl apply -f -
```

The environment file needs the keys referenced by the Kubernetes manifests, including database credentials and authentication settings. Never commit secret values or include them in screenshots.

## Connect to EKS and deploy

Replace `<AWS_PROFILE>` with the AWS CLI profile that has access to the cluster:

```bash
aws eks update-kubeconfig \
  --region us-west-2 \
  --name project2 \
  --profile <AWS_PROFILE>
```

Check the cluster connection:

```bash
kubectl config current-context
kubectl get nodes
```

Apply the Kubernetes manifests:

```bash
kubectl apply -f k8s/
```

Check the Deployments, Pods, Services, and storage claims:

```bash
kubectl get deployments,pods,services,pvc -n default
```

Wait for the application Pods to become ready. The database PVCs should show `Bound`.

## Access the web apps

Get the AWS LoadBalancer hostnames:

```bash
kubectl get services enter-data results -n default -o wide
```

Open the hostnames in a browser using `http://`:

- Enter Data: `http://<enter-data-load-balancer-hostname>`
- Show Results: `http://<results-load-balancer-hostname>`

The Services expose the web apps on port 80. Authentication, Analytics, MySQL, and MongoDB are accessed within the cluster.

## Horizontal Pod Autoscaler

The HPA in [`k8s/autoscaling-auth.yaml`](k8s/autoscaling-auth.yaml) targets the `auth-service` Deployment. It uses a 60% CPU utilization target and allows between 1 and 30 replicas.

Check its status with:

```bash
kubectl get hpa auth-service -n default
kubectl describe hpa auth-service -n default
```

The cluster needs Metrics Server for CPU metrics. The load-testing script also uses `kubectl top`, so the person running it needs permission to view pod metrics.

## Run the load tests

The k6 tests run inside the cluster and send login requests to:

```text
http://auth-service:5001/login
```

Local k6 installation is not required. The test Pod uses credentials from `app-secrets`; do not place credentials in the JavaScript files.

Run a short smoke test:

```bash
kubectl apply -f k8s/metrics-reader-rbac.yaml
kubectl create configmap k6-smoke-script \
  --from-file=k6/smoke-test.js \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k6/smoke-test.yaml
```

Check its result:

```bash
kubectl logs pod/k6-smoke-test -n default
kubectl delete pod k6-smoke-test -n default
```

Run the automated quick test:

```bash
QUICK_TEST=true bash k6/run-test.sh
```

Run the full load test:

```bash
bash k6/run-test.sh
```

The quick scenario lasts about 40 seconds and briefly increases from 1 to 2 virtual users. The current full scenario lasts about 20 minutes and it ramps up from low demand to 50 virtual users, holds the peak, then reduces traffic to observe scale-in.

The script creates or updates a ConfigMap so the k6 Pod can read `scaling.js`. It also starts monitoring, saves test output under a timestamped directory in `k6/results/`, and removes the test Pod after a successful run.

The k6 thresholds require:

- Fewer than 5% of HTTP requests to fail
- More than 95% of checks to pass

## Analyze test results

Create a virtual environment and install the charting dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install pandas matplotlib
```

Pass the timestamped results directory created by the test to the analysis script:

```bash
python k6/analyze.py k6/results/<timestamp>
```

The script creates charts and a `summary.csv` in the results directory’s `charts/` folder. The charts cover replicas, CPU use, response time, throughput, request failures, and virtual users.

## Saved results and evidence

The repository includes saved metrics under [`k6/results/`](k6/results/), including:

- `scaling.csv` and `resources.csv`
- `monitor-test/scaling.csv` and `monitor-test/resources.csv`
- `smoke-test/summary.txt`

Autoscaling screenshots are in [`partB/`](partB/), and additional test summaries, samples, and screenshots are in [`project2-evidence/`](project2-evidence/).

An archived successful run in [`project2-evidence/k6-summary-aws.txt`](project2-evidence/k6-summary-aws.txt) reached 50 virtual users and recorded 785,229 login requests, 0% HTTP request failures, 100% of checks passing, a 15.42 ms average response time, a 68.71 ms p95 response time, and about 1,007 requests per second. The archived HPA evidence shows scale-out from 1 to 14 replicas and scale-in back to 1. Use the output from a new run when reporting new results.

## Storage limitation

MySQL and MongoDB each have a PersistentVolumeClaim requesting 8 GiB, bound to a 15 GiB PersistentVolume. These PVs use `hostPath`, which stores data on a node’s local filesystem. This demonstrates PV/PVC configuration, but it is not reliable production storage for a multi-node cluster if a database Pod moves to a different node.
