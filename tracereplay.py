"""Replay failed HTTP traces from a JSONL log with capped retries."""

import argparse
import json
import sys
from pathlib import Path

from trace_store import TraceStore

MAX_RETRIES_LIMIT = 5


def load_traces(path):
    """Parse a JSONL file into a list of trace dicts."""
    traces = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for lineno, raw in enumerate(handle, start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError("line %d: %s" % (lineno, exc.msg)) from exc
            if not isinstance(record, dict) or "id" not in record or "url" not in record:
                raise ValueError("line %d: missing id or url" % lineno)
            traces.append(record)
    return traces


def dry_run(trace):
    """Deterministic transport: fail when the recorded status is a 5xx."""
    expected = int(trace.get("expected_status") or 200)
    if expected >= 500:
        return None, "upstream status %d" % expected
    return expected, None


def replay(store, transport, max_retries=2, limit=None):
    """Attempt every pending trace, capping attempts per trace."""
    summary = {"attempts": 0, "failed": 0, "replayed": 0}
    for trace in store.pending(limit):
        for attempt in range(1, max_retries + 1):
            status, error = transport(trace)
            store.record_attempt(trace["id"], attempt, status, error)
            summary["attempts"] += 1
            if error is None:
                store.mark_replayed(trace["id"])
                summary["replayed"] += 1
                break
        else:
            summary["failed"] += 1
    return summary


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="tracereplay")
    parser.add_argument("log", help="JSONL file of failed HTTP traces")
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--db", default="traces.sqlite3")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args(argv)
    if not 1 <= args.max_retries <= MAX_RETRIES_LIMIT:
        parser.error("--max-retries must be between 1 and %d" % MAX_RETRIES_LIMIT)
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    return args


def main(argv=None):
    args = parse_args(argv)
    try:
        traces = load_traces(args.log)
    except (OSError, ValueError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    with TraceStore(args.db) as store:
        for trace in traces:
            store.upsert(trace)
        summary = replay(store, dry_run, max_retries=args.max_retries, limit=args.limit)
    print(json.dumps(summary, sort_keys=True))
    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
