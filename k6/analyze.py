import argparse
import json
from pathlib import Path

import pandas as pd
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt


INTERVAL = "10s"
CPU_TARGET = 60


def load_k6_results(path):
    metrics = {
        "http_req_duration": [],
        "http_req_failed": [],
        "http_reqs": [],
        "vus": [],
    }

    with open(path, "r") as file:
        for line in file:
            entry = json.loads(line)

            if entry.get("type") != "Point":
                continue

            metric = entry.get("metric")

            if metric not in metrics:
                continue

            data = entry["data"]

            metrics[metric].append({
                "timestamp": data["time"],
                "value": data["value"],
            })

    frames = {}

    for metric, rows in metrics.items():
        df = pd.DataFrame(rows, columns=["timestamp", "value"])

        df["timestamp"] = pd.to_datetime(
            df["timestamp"], utc=True
        )

        frames[metric] = df.set_index("timestamp").sort_index()

    return frames


def load_scaling_results(path):
    df = pd.read_csv(path)

    df["timestamp"] = pd.to_datetime(
        df["timestamp"], utc=True
    )

    return df.sort_values("timestamp")


def elapsed_minutes(timestamps, start_time):
    return (timestamps - start_time).total_seconds() / 60


def save_chart(fig, name, output_dir):
    fig.tight_layout()

    fig.savefig(
        output_dir / name,
        dpi=300,
        bbox_inches="tight",
    )

    plt.close(fig)

    print(f"Created: {name}")


def plot_replicas(scaling, start_time, output_dir):
    fig, ax = plt.subplots(figsize=(12, 5))

    time = elapsed_minutes(
        pd.DatetimeIndex(scaling["timestamp"]),
        start_time,
    )

    ax.step(
        time,
        scaling["current_replicas"],
        where="post",
        label="Current Replicas",
    )

    ax.step(
        time,
        scaling["desired_replicas"],
        where="post",
        linestyle="--",
        label="Desired Replicas",
    )

    ax.step(
        time,
        scaling["ready_replicas"],
        where="post",
        linestyle=":",
        label="Ready Replicas",
    )

    ax.set_title("Number of Replicas over Time")
    ax.set_xlabel("Time (minutes)")
    ax.set_ylabel("Number of Replicas")
    ax.set_ylim(bottom=0)
    ax.legend()
    ax.grid(alpha=0.3)

    save_chart(fig, "01_replicas.png", output_dir)


def plot_cpu(scaling, start_time, output_dir):
    fig, ax = plt.subplots(figsize=(12, 5))

    time = elapsed_minutes(
        pd.DatetimeIndex(scaling["timestamp"]),
        start_time,
    )

    ax.plot(
        time,
        scaling["cpu_percent"],
        label="Average CPU Utilization",
    )

    ax.axhline(
        CPU_TARGET,
        linestyle="--",
        color="red",
        label="HPA Target (60%)",
    )

    ax.set_title("CPU Utilization over Time")
    ax.set_xlabel("Time (minutes)")
    ax.set_ylabel("CPU Utilization (% of request)")
    ax.set_ylim(bottom=0)
    ax.legend()
    ax.grid(alpha=0.3)

    save_chart(fig, "02_cpu_utilization.png", output_dir)


def plot_response_time(metrics, start_time, output_dir):
    response = metrics["http_req_duration"]["value"]

    grouped = response.resample(
        INTERVAL, origin=start_time
    )

    average = grouped.mean()
    p95 = grouped.quantile(0.95)

    fig, ax = plt.subplots(figsize=(12, 5))

    ax.plot(
        elapsed_minutes(average.index, start_time),
        average,
        label="Average",
    )

    ax.plot(
        elapsed_minutes(p95.index, start_time),
        p95,
        label="p95",
    )

    ax.set_title("Response Time over Time")
    ax.set_xlabel("Time (minutes)")
    ax.set_ylabel("Response Time (ms)")
    ax.legend()
    ax.grid(alpha=0.3)

    save_chart(fig, "03_response_time.png", output_dir)


def plot_throughput(metrics, start_time, output_dir):
    requests = metrics["http_reqs"]["value"]

    throughput = requests.resample(
        INTERVAL, origin=start_time
    ).sum() / pd.Timedelta(INTERVAL).total_seconds()

    fig, ax = plt.subplots(figsize=(12, 5))

    ax.plot(
        elapsed_minutes(throughput.index, start_time),
        throughput,
    )

    ax.set_title("Throughput over Time")
    ax.set_xlabel("Time (minutes)")
    ax.set_ylabel("Requests per Second")
    ax.grid(alpha=0.3)

    save_chart(fig, "04_throughput.png", output_dir)


def plot_error_rate(metrics, start_time, output_dir):
    errors = metrics["http_req_failed"]["value"]

    error_rate = errors.resample(
        INTERVAL, origin=start_time
    ).mean() * 100

    fig, ax = plt.subplots(figsize=(12, 5))

    ax.plot(
        elapsed_minutes(error_rate.index, start_time),
        error_rate,
        label="HTTP Error Rate",
    )

    ax.axhline(
        5,
        color="red",
        linestyle="--",
        label="Error Threshold (5%)",
    )

    ax.set_title("Error Rate over Time")
    ax.set_xlabel("Time (minutes)")
    ax.set_ylabel("Error Rate (%)")
    ax.set_ylim(bottom=0)
    ax.legend()
    ax.grid(alpha=0.3)

    save_chart(fig, "05_error_rate.png", output_dir)


def plot_virtual_users(metrics, start_time, output_dir):
    vus = metrics["vus"]["value"]

    if vus.empty:
        print("No virtual user metrics available.")
        return

    vus = vus.resample(
        INTERVAL, origin=start_time
    ).last()

    fig, ax = plt.subplots(figsize=(12, 5))

    ax.step(
        elapsed_minutes(vus.index, start_time),
        vus,
        where="post",
    )

    ax.set_title("Virtual Users over Time")
    ax.set_xlabel("Time (minutes)")
    ax.set_ylabel("Virtual Users")
    ax.grid(alpha=0.3)

    save_chart(fig, "06_virtual_users.png", output_dir)


def save_summary(metrics, scaling, output_dir):
    response = metrics["http_req_duration"]["value"]
    errors = metrics["http_req_failed"]["value"]
    requests = metrics["http_reqs"]["value"]

    summary = {
        "total_requests": requests.sum(),
        "average_response_time_ms": response.mean(),
        "median_response_time_ms": response.median(),
        "p95_response_time_ms": response.quantile(0.95),
        "p99_response_time_ms": response.quantile(0.99),
        "maximum_response_time_ms": response.max(),
        "http_error_rate_percent": errors.mean() * 100,
        "maximum_current_replicas": scaling[
            "current_replicas"
        ].max(),
        "maximum_ready_replicas": scaling[
            "ready_replicas"
        ].max(),
        "average_cpu_percent": scaling[
            "cpu_percent"
        ].mean(),
        "maximum_cpu_percent": scaling[
            "cpu_percent"
        ].max(),
    }

    df = pd.DataFrame(
        list(summary.items()),
        columns=["metric", "value"],
    )

    df.to_csv(output_dir / "summary.csv", index=False)

    print("\nTest Summary:")

    for metric, value in summary.items():
        print(f"{metric}: {value:.2f}")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "results_dir",
        help="Path to the load test results directory",
    )

    args = parser.parse_args()

    results_dir = Path(args.results_dir)
    output_dir = results_dir / "charts"

    output_dir.mkdir(parents=True, exist_ok=True)

    print("Loading test results...")

    metrics = load_k6_results(
        results_dir / "k6-results.json"
    )

    scaling = load_scaling_results(
        results_dir / "scaling.csv"
    )

    required = [
        "http_req_duration",
        "http_req_failed",
        "http_reqs",
    ]

    for metric in required:
        if metrics[metric].empty:
            raise ValueError(f"Missing k6 metric: {metric}")

    if scaling.empty:
        raise ValueError("No Kubernetes scaling data found.")

    start_time = metrics[
        "http_reqs"
    ].index.min()

    plot_replicas(scaling, start_time, output_dir)
    plot_cpu(scaling, start_time, output_dir)
    plot_response_time(metrics, start_time, output_dir)
    plot_throughput(metrics, start_time, output_dir)
    plot_error_rate(metrics, start_time, output_dir)
    plot_virtual_users(metrics, start_time, output_dir)

    save_summary(metrics, scaling, output_dir)

    print(f"\nAnalysis completed: {output_dir}")


if __name__ == "__main__":
    main()