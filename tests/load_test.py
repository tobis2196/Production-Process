"""Small dependency-free HTTP load generator for HPA demonstrations."""

import argparse
import json
import statistics
import threading
import time
from collections import Counter
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen


def worker(base_url, host_header, paths, deadline, timeout, results, lock):
    index = 0
    while time.monotonic() < deadline:
        path = paths[index % len(paths)]
        index += 1
        started = time.monotonic()
        status = 0
        try:
            headers = {"Host": host_header} if host_header else {}
            request = Request(
                urljoin(base_url.rstrip('/') + '/', path.lstrip('/')),
                headers=headers,
            )
            with urlopen(request, timeout=timeout) as response:
                response.read()
                status = response.status
        except HTTPError as error:
            status = error.code
        except (URLError, TimeoutError):
            status = 0

        latency = time.monotonic() - started
        with lock:
            results["latencies"].append(latency)
            results["statuses"][status] += 1


def percentile(values, percentage):
    if not values:
        return 0
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(len(ordered) * percentage))
    return ordered[index]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--duration", type=int, default=300)
    parser.add_argument("--concurrency", type=int, default=40)
    parser.add_argument("--timeout", type=float, default=5)
    parser.add_argument("--host-header", default="")
    parser.add_argument("--paths", nargs="+", default=["/login", "/upload", "/videos"])
    parser.add_argument("--output", default="load-test-result.json")
    args = parser.parse_args()

    if args.duration < 1 or args.concurrency < 1:
        parser.error("duration and concurrency must be positive")

    results = {"latencies": [], "statuses": Counter()}
    lock = threading.Lock()
    started = time.monotonic()
    deadline = started + args.duration
    threads = [
        threading.Thread(
            target=worker,
            args=(
                args.base_url,
                args.host_header,
                args.paths,
                deadline,
                args.timeout,
                results,
                lock,
            ),
        )
        for _ in range(args.concurrency)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    elapsed = time.monotonic() - started
    total = len(results["latencies"])
    successful = sum(
        count for status, count in results["statuses"].items() if 200 <= status < 400
    )
    summary = {
        "base_url": args.base_url,
        "paths": args.paths,
        "duration_seconds": round(elapsed, 2),
        "concurrency": args.concurrency,
        "requests": total,
        "successful_requests": successful,
        "failed_requests": total - successful,
        "requests_per_second": round(total / elapsed, 2),
        "mean_latency_ms": round(statistics.mean(results["latencies"]) * 1000, 2),
        "p95_latency_ms": round(percentile(results["latencies"], 0.95) * 1000, 2),
        "status_counts": dict(sorted(results["statuses"].items())),
    }
    with open(args.output, "w", encoding="utf-8") as output_file:
        json.dump(summary, output_file, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
