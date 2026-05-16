import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tracereplay
from trace_store import TraceStore


def record(trace_id, status=200):
    return {"id": trace_id, "url": "https://collector.test/ingest", "status": status}


class LoadTracesTest(unittest.TestCase):
    def test_skips_blank_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "failures.jsonl"
            path.write_text(json.dumps(record("a")) + "\n\n", encoding="utf-8")
            self.assertEqual(len(tracereplay.load_traces(path)), 1)

    def test_rejects_missing_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "failures.jsonl"
            path.write_text('{"url": "https://collector.test/x"}\n', encoding="utf-8")
            with self.assertRaises(ValueError):
                tracereplay.load_traces(path)

    def test_rejects_broken_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "failures.jsonl"
            path.write_text("{not json}\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                tracereplay.load_traces(path)


class ReplayTest(unittest.TestCase):
    def setUp(self):
        self.store = TraceStore(":memory:")
        self.addCleanup(self.store.close)

    def test_success_on_first_attempt(self):
        self.store.upsert(record("a", 200))
        summary = tracereplay.replay(self.store, tracereplay.dry_run, max_retries=2)
        self.assertEqual(summary, {"attempts": 1, "failed": 0, "replayed": 1})

    def test_exhausts_retries(self):
        self.store.upsert(record("b", 503))
        summary = tracereplay.replay(self.store, tracereplay.dry_run, max_retries=2)
        self.assertEqual(summary["attempts"], 2)
        self.assertEqual(summary["failed"], 1)
        self.assertEqual(summary["replayed"], 0)
        self.assertEqual(self.store.attempt_count("b"), 2)

    def test_limit_caps_batch(self):
        self.store.upsert(record("c", 200))
        self.store.upsert(record("d", 200))
        summary = tracereplay.replay(
            self.store, tracereplay.dry_run, max_retries=1, limit=1
        )
        self.assertEqual(summary["replayed"], 1)
        self.assertEqual(len(self.store.pending()), 1)
