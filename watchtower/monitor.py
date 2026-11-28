"""Live monitoring: a tiny stdlib HTTP dashboard (no dependencies).

Serves a status page that auto-refreshes every 5 seconds and shows the
current run stage, last event, elapsed time, event count, plus the tail
of the latest trace. Read-only: it never accepts commands, so the
dashboard cannot steer the agent.

Run: `python3 run.py serve`  (default http://127.0.0.1:8765)
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="5">
<title>Watchtower — live monitor</title>
<style>
body{font-family:system-ui,sans-serif;max-width:760px;margin:40px auto;padding:0 16px;color:#1a1a2e;background:#f7f7fb}
h1{font-size:22px}.card{background:#fff;border:1px solid #dfe3ee;border-radius:10px;padding:16px 20px;margin:12px 0}
.k{color:#666;font-size:13px;text-transform:uppercase;letter-spacing:.04em}
.v{font-size:20px;font-weight:600}pre{background:#111827;color:#e5e7eb;border-radius:8px;padding:12px;overflow:auto;font-size:12px}
.ok{color:#15803d}.stop{color:#b91c1c}
</style></head><body>
<h1>🗼 Watchtower — live monitor</h1>
<div class="card"><div class="k">Run</div><div class="v">__RUN_ID__</div>
<div class="k">Stage</div><div class="v">__STAGE__ — __LAST_EVENT__</div>
<div class="k">Elapsed / Events</div><div class="v">__ELAPSED__s · __EVENTS__ events</div>
<div class="k">Updated</div><div>__UPDATED__</div></div>
<div class="card"><div class="k">Latest trace events</div><pre>__TAIL__</pre></div>
<p style="color:#666;font-size:13px">Read-only monitor. To stop the agent, create <code>state/STOP</code>
or run <code>python3 run.py kill</code>. Auto-refreshes every 5s.</p>
</body></html>
"""


def make_handler(traces_dir: Path):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # noqa: D102 — keep the console clean
            pass

        def do_GET(self):  # noqa: N802
            status_path = traces_dir / "status.json"
            try:
                status = json.loads(status_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                status = {"run_id": "— (no run yet)", "stage": "idle",
                          "last_event": "waiting for first run",
                          "elapsed_seconds": 0, "events": 0, "updated": "—"}
            tail = ""
            run_id = status.get("run_id", "")
            if run_id and run_id != "— (no run yet)":
                trace_path = traces_dir / f"{run_id}.jsonl"
                try:
                    lines = trace_path.read_text(encoding="utf-8").splitlines()[-12:]
                    tail = "\n".join(lines)
                except OSError:
                    tail = "(trace not found)"
            html = (PAGE.replace("__RUN_ID__", str(status.get("run_id", "—")))
                        .replace("__STAGE__", str(status.get("stage", "—")))
                        .replace("__LAST_EVENT__", str(status.get("last_event", "—")))
                        .replace("__ELAPSED__", str(status.get("elapsed_seconds", 0)))
                        .replace("__EVENTS__", str(status.get("events", 0)))
                        .replace("__UPDATED__", str(status.get("updated", "—")))
                        .replace("__TAIL__", tail.replace("&", "&amp;").replace("<", "&lt;")))
            body = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def serve(traces_dir: Path, host: str = "127.0.0.1", port: int = 8765) -> None:
    server = ThreadingHTTPServer((host, port), make_handler(traces_dir))
    print(f"Watchtower live monitor: http://{host}:{port}  (Ctrl-C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nMonitor stopped.")
