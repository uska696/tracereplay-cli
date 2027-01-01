# tracereplay-cli

Replay failed HTTP traces from a JSONL log against a local SQLite store, with a
capped number of retries per trace. Traces are upserted by id, so re-running the
same log never duplicates rows.

```
python tracereplay.py failures.jsonl --max-retries 2
{"attempts": 3, "failed": 0, "replayed": 2}
```

Each attempt is written to the `attempts` table so the retry history stays
auditable. Exit code is 0 when every trace replays, 1 when some still fail, and
2 when the log cannot be read.

Tests: `python -m unittest discover -s tests`.
