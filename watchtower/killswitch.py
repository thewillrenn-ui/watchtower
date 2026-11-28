"""Kill switch: one file, checked before every step, plus signals.

Creating `state/STOP` (or running `run.py kill`) halts the agent:
- the run loop checks before each stage and before each item;
- an in-flight fetch is bounded by its timeout and then abandoned;
- the trace records a `killed` event and the run exits non-zero;
- nothing is half-written: the briefing is only published at the end
  of a clean run, so a killed run leaves the previous briefing intact.

`run.py resume` removes the file. SIGINT/SIGTERM trigger the same
graceful stop path.
"""

from __future__ import annotations

import signal
from pathlib import Path

_stop_requested = False


def _on_signal(signum, frame):  # noqa: ARG001
    global _stop_requested
    _stop_requested = True


def arm_signal_handlers() -> None:
    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)


def is_stopped(kill_path: Path) -> bool:
    return _stop_requested or kill_path.exists()


def engage(kill_path: Path) -> Path:
    kill_path.parent.mkdir(parents=True, exist_ok=True)
    kill_path.write_text(
        "Watchtower kill switch engaged. Remove this file to resume.\n",
        encoding="utf-8")
    return kill_path


def disengage(kill_path: Path) -> bool:
    if kill_path.exists():
        kill_path.unlink()
        return True
    return False


class KillSwitch:
    """Checked by the agent before every stage and every item."""

    def __init__(self, kill_path: Path):
        self.kill_path = kill_path

    def check(self) -> bool:
        return is_stopped(self.kill_path)

    def engage(self) -> Path:
        return engage(self.kill_path)

    def disengage(self) -> bool:
        return disengage(self.kill_path)
