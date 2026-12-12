"""Concurrent load check against a running Citizen server.

Usage: python3 tools/loadtest.py http://127.0.0.1:8765 50
Reports latency percentiles for /health; deterministic ask load
needs a session token in CITIZEN_LOADTEST_TOKEN.
"""
import concurrent.futures
import os
import statistics
import sys
import time
import urllib.request


def hit(url, token=None):
    start = time.perf_counter()
    request = urllib.request.Request(url)
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=10) as response:
        response.read()
    return (time.perf_counter() - start) * 1000


def main():
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 50
    token = os.environ.get("CITIZEN_LOADTEST_TOKEN")
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        latencies = sorted(pool.map(lambda _: hit(base + "/health", token),
                                    range(count)))
    print(f"{count} kérés, p50={statistics.median(latencies):.0f} ms, "
          f"p95={latencies[int(count * 0.95) - 1]:.0f} ms, "
          f"max={latencies[-1]:.0f} ms")


if __name__ == "__main__":
    main()
