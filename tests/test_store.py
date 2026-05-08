import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trace_store import TraceStore


def sample(trace_id, status=200):
    return {
        "id": trace_id,
        "method": "post",
        "url": "https://collector.test/ingest",
        "headers": {"content-type": "application/json"},
        "body": '{"event": "click"}',
        "status": status,
    }


class TraceStoreTest(unittest.TestCase):
    def setUp(self):
        self.store = TraceStore(":memory:")
        self.addCleanup(self.store.close)

    def test_upsert_is_idempotent(self):
        self.store.upsert(sample("a"))
        self.store.upsert(sample("a"))
        self.assertEqual(len(self.store.pending()), 1)

    def test_pending_keeps_insert_order(self):
        self.store.upsert(sample("first"))
        self.store.upsert(sample("second"))
        ids = [row["id"] for row in self.store.pending()]
        self.assertEqual(ids, ["first", "second"])

    def test_attempt_history_and_status(self):
        self.store.upsert(sample("a", 503))
        self.store.record_attempt("a", 1, None, "upstream status 503")
        self.store.record_attempt("a", 2, 200, None)
        self.assertEqual(self.store.attempt_count("a"), 2)
        row = self.store.pending()[0]
        self.assertEqual(row["attempts"], 2)
        self.assertEqual(row["last_status"], 200)

    def test_mark_replayed_hides_trace(self):
        self.store.upsert(sample("a"))
        self.store.mark_replayed("a")
        self.assertEqual(self.store.pending(), [])

    def test_file_backed_store_reopens(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "traces.sqlite3"
            with TraceStore(path) as store:
                store.upsert(sample("a"))
            with TraceStore(path) as store:
                self.assertEqual(len(store.pending()), 1)
