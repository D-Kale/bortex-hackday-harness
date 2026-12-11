#!/usr/bin/env python3
"""Benchmark a local triage HTTP endpoint against a BorTex ticket dataset.

Stdlib only. Example:

  python3 cli-tools/bortex-bench.py \\
    --dataset datasets/tickets_10_easy.json \\
    --url http://127.0.0.1:5678/webhook/triage
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

PRIORITY_KEYS = (
    "predicted_priority",
    "priority",
    "expected_priority",
    "triage_priority",
)


def percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * (p / 100.0)
    lo = int(k)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = k - lo
    return sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac


def extract_priority(payload: Any) -> str | None:
    if payload is None:
        return None
    if isinstance(payload, str):
        text = payload.strip().lower()
        return text or None
    if isinstance(payload, list) and payload:
        return extract_priority(payload[0])
    if not isinstance(payload, dict):
        return None
    for key in PRIORITY_KEYS:
        if key in payload and payload[key] is not None:
            return str(payload[key]).strip().lower()
    data = payload.get("data")
    if data is not None:
        return extract_priority(data)
    body = payload.get("body")
    if body is not None:
        return extract_priority(body)
    json_field = payload.get("json")
    if json_field is not None:
        return extract_priority(json_field)
    return None


def load_dataset(path: Path) -> list[dict[str, Any]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "tickets" in raw:
        raw = raw["tickets"]
    if not isinstance(raw, list):
        raise ValueError("Dataset must be a JSON array of tickets")
    tickets = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"Ticket at index {i} is not an object")
        tickets.append(item)
    return tickets


def post_json(url: str, body: dict[str, Any], timeout: float) -> tuple[int, Any, float]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            elapsed = time.perf_counter() - t0
            raw = resp.read()
            parsed: Any
            try:
                parsed = json.loads(raw.decode("utf-8")) if raw else None
            except json.JSONDecodeError:
                parsed = raw.decode("utf-8", errors="replace")
            return int(resp.status), parsed, elapsed
    except urllib.error.HTTPError as exc:
        elapsed = time.perf_counter() - t0
        raw = exc.read()
        parsed: Any
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else {"error": str(exc)}
        except json.JSONDecodeError:
            parsed = raw.decode("utf-8", errors="replace")
        return int(exc.code), parsed, elapsed
    except Exception as exc:  # timeout, connection refused, etc.
        elapsed = time.perf_counter() - t0
        raise RuntimeError(str(exc)) from exc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="POST dataset tickets to a local webhook and score triage quality."
    )
    parser.add_argument(
        "--dataset",
        required=True,
        help="Path to tickets_*.json",
    )
    parser.add_argument(
        "--url",
        default="http://127.0.0.1:5678/webhook/triage",
        help="Local HTTP POST endpoint (n8n webhook, etc.)",
    )
    parser.add_argument("--timeout", type=float, default=15.0, help="Per-request timeout in seconds")
    parser.add_argument(
        "--sleep",
        type=float,
        default=0.0,
        help="Optional delay between requests (seconds)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="If > 0, only send the first N tickets",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    dataset_path = Path(args.dataset)
    if not dataset_path.is_file():
        print(f"ERROR: dataset not found: {dataset_path}", file=sys.stderr)
        return 2

    tickets = load_dataset(dataset_path)
    if args.limit > 0:
        tickets = tickets[: args.limit]

    latencies: list[float] = []
    http_errors = 0
    transport_errors = 0
    compared = 0
    matches = 0
    mismatches: list[dict[str, Any]] = []

    wall0 = time.perf_counter()
    for ticket in tickets:
        payload = {k: v for k, v in ticket.items() if k != "expected_priority"}
        try:
            status, body, elapsed = post_json(args.url, payload, args.timeout)
        except RuntimeError as exc:
            transport_errors += 1
            print(f"  TRANSPORT {ticket.get('id')}: {exc}")
            if args.sleep:
                time.sleep(args.sleep)
            continue

        latencies.append(elapsed)
        if status >= 400:
            http_errors += 1

        expected = str(ticket.get("expected_priority", "")).strip().lower()
        predicted = extract_priority(body)
        if expected:
            compared += 1
            if predicted == expected:
                matches += 1
            else:
                mismatches.append(
                    {
                        "id": ticket.get("id"),
                        "expected": expected,
                        "predicted": predicted,
                        "http_status": status,
                    }
                )
        if args.sleep:
            time.sleep(args.sleep)

    wall = time.perf_counter() - wall0
    n = len(tickets)
    ok_n = len(latencies)
    mean = statistics.mean(latencies) if latencies else 0.0
    p95 = percentile(sorted(latencies), 95.0) if latencies else 0.0
    throughput = (ok_n / wall) if wall > 0 else 0.0
    accuracy = (matches / compared) if compared else 0.0

    report = {
        "dataset": str(dataset_path),
        "url": args.url,
        "tickets": n,
        "http_ok_or_responded": ok_n,
        "http_errors": http_errors,
        "transport_errors": transport_errors,
        "latency_mean_s": round(mean, 4),
        "latency_p95_s": round(p95, 4),
        "wall_s": round(wall, 4),
        "throughput_rps": round(throughput, 4),
        "priority_compared": compared,
        "priority_matches": matches,
        "priority_accuracy": round(accuracy, 4),
        "mismatch_sample": mismatches[:15],
        "mismatch_total": len(mismatches),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if transport_errors == n:
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nAborted.", file=sys.stderr)
        sys.exit(130)
