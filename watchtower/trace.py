"""Audit trail: every run writes a JSONL trace and a live status file.

The trace is the receipt. Each event records what the agent saw (hashes,
not full payloads for quarantined items), what it decided, which tool it
called and what came back. A judge can replay a run from its trace alone.

status.json is the live-monitoring feed: the monitor dashboard reads it.
"""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def sha(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:12]


class Trace:
    def __init__(self, traces_dir: Path, run_id: str):
        self.run_id = run_id
        self.path = traces_dir / f"{run_id}.jsonl"
        self.summary_path = traces_dir / f"{run_id}.summary.json"
        self.status_path = traces_dir / "status.json"
        self.seq = 0
        self.started = time.monotonic()
        self.events: list[dict] = []
        traces_dir.mkdir(parents=True, exist_ok=True)
        self.event("run", "started", {"run_id": run_id})

    def event(self, stage: str, event: str, detail: dict | None = None) -> dict:
        self.seq += 1
        record = {
            "ts": _now(), "run_id": self.run_id, "seq": self.seq,
            "stage": stage, "event": event, "detail": detail or {},
        }
        self.events.append(record)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._write_status(stage, event)
        return record

    def _write_status(self, stage: str, event: str) -> None:
        status = {
            "run_id": self.run_id, "updated": _now(),
            "stage": stage, "last_event": event,
            "elapsed_seconds": round(time.monotonic() - self.started, 1),
            "events": self.seq,
        }
        try:
            self.status_path.write_text(json.dumps(status, indent=2), encoding="utf-8")
        except OSError:
            pass

    def close(self, outcome: str, counts: dict) -> dict:
        summary = {
            "run_id": self.run_id, "finished": _now(), "outcome": outcome,
            "elapsed_seconds": round(time.monotonic() - self.started, 1),
            "events": self.seq, "counts": counts,
        }
        self.event("run", "finished", summary)
        self.summary_path.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        return summary
