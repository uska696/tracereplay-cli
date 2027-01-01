import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tracereplay import main


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def write_log(self, records):
        path = self.dir / "failures.jsonl"
        path.write_text(
            "\n".join(json.dumps(item) for item in records) + "\n", encoding="utf-8"
        )
        return path

    def test_success_exits_zero(self):
        path = self.write_log([{"id": "a", "url": "https://collector.test/x", "status": 200}])
        code = main([str(path), "--db", str(self.dir / "t.db"), "--max-retries", "2"])
        self.assertEqual(code, 0)

    def test_failed_trace_exits_one(self):
        path = self.write_log([{"id": "a", "url": "https://collector.test/x", "status": 503}])
        code = main([str(path), "--db", str(self.dir / "t.db"), "--max-retries", "2"])
        self.assertEqual(code, 1)

    def test_missing_file_exits_two(self):
        code = main([str(self.dir / "nope.jsonl"), "--db", str(self.dir / "t.db")])
        self.assertEqual(code, 2)

    def test_bad_retry_cap_rejected(self):
        with self.assertRaises(SystemExit):
            main(["x.jsonl", "--max-retries", "0"])
