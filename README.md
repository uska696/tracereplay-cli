# tracereplay-cli

Replay failed HTTP traces from a JSONL log against a local SQLite store, with a
capped number of retries per trace. Traces are read from the log, upserted into
the store, then attempted until they succeed or the retry cap is reached.

```
python tracereplay.py failures.jsonl --max-retries 2
```

Each attempt is written to the `attempts` table so the retry history stays
auditable. Exit code is 0 when every trace replays, 1 when some still fail, and
2 when the log cannot be read. Tests run with `python -m unittest discover -s tests`.
