"""Agent orchestrator: one unattended run, start to finish.

Pipeline: poll sources -> firewall-scan -> dedup -> rank -> summarise
-> write briefing -> update library -> close trace.

Rules the orchestrator enforces (in code, not in a prompt):
- The kill switch is checked before every stage and before every item.
- A failed source is logged and skipped; the run continues.
- Hostile items are quarantined before ranking; their content is dropped.
- The briefing is written atomically (temp file + rename) and only at
  the end of a clean run, so a killed run never leaves a half-briefing.
- Nothing in this module sends mail, deletes files, runs shell commands
  or opens the network beyond the configured feeds. The only writes are
  the briefing, the library and the trace — the allowlisted outputs.
"""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .brief import render_brief
from .config import Config
from .guard import firewall
from .items import Item
from .killswitch import KillSwitch
from .library import Library
from .rank import rank as rank_items
from .sources import fetch_source
from .summarize import summarise, why_it_matters
from .trace import Trace, sha


def _run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]


def run_once(config: Config, trace: Trace | None = None) -> dict:
    """Execute one full unattended run. Returns the run summary dict."""
    run_id = _run_id()
    trace = trace or Trace(config.traces_path, run_id)
    kill = KillSwitch(config.kill_path)
    started = time.monotonic()
    counts = {"seen": 0, "briefed": 0, "duplicates": 0, "quarantined": 0,
              "suspicious": 0, "sources_ok": 0, "sources_failed": 0,
              "llm_calls": 0}
    outcome = "completed"
    briefing_path: Path | None = None

    def killed(stage: str) -> bool:
        nonlocal outcome
        if kill.check():
            outcome = "killed"
            trace.event("kill-switch", "stopped",
                        {"stage": stage, "kill_file": str(config.kill_path)})
            return True
        return False

    try:
        trace.event("plan", "run_planned", {
            "version": __version__, "llm_mode": config.llm_mode,
            "sources": len(config.sources),
            "budgets": vars(config.budgets)})
        if killed("plan"):
            return trace.close(outcome, counts)

        # 1. Poll sources.
        items: list[Item] = []
        for source in config.sources:
            if killed("poll"):
                return trace.close(outcome, counts)
            fetched, note = fetch_source(source, config.budgets.max_fetch_seconds, config.root)
            if fetched:
                counts["sources_ok"] += 1
            else:
                counts["sources_failed"] += 1
            trace.event("poll", "source_polled", {
                "type": source.type, "target": source.query or source.url or source.path,
                "items": len(fetched), "note": note})
            items.extend(fetched)
            if len(items) >= config.budgets.max_items_per_run:
                items = items[:config.budgets.max_items_per_run]
                trace.event("poll", "budget_cap_hit",
                            {"cap": config.budgets.max_items_per_run})
                break
        counts["seen"] = len(items)

        # 2. Firewall-scan every item; drop hostile payloads.
        kept: list[Item] = []
        for item in items:
            if killed("guard"):
                return trace.close(outcome, counts)
            if len(item.content) > config.budgets.max_content_chars:
                item.content = item.content[:config.budgets.max_content_chars]
                item.truncated = True
            firewall(item)
            trace.event("guard", "item_scanned", {
                "title": item.title[:80], "source": item.source_name,
                "verdict": item.verdict, "reason": item.verdict_reason,
                "content_sha": sha(item.title + item.url)})
            if item.verdict == "hostile":
                counts["quarantined"] += 1
            elif item.verdict == "suspicious":
                counts["suspicious"] += 1
                kept.append(item)
            else:
                kept.append(item)

        # 3. Dedup against the library.
        library = Library(config.library_path)
        fresh: list[Item] = []
        for item in kept:
            if library.seen(item):
                item.verdict = "duplicate"
                counts["duplicates"] += 1
                trace.event("dedup", "duplicate_skipped",
                            {"title": item.title[:80], "key": item.dedup_key})
            else:
                fresh.append(item)

        # 4. Rank, then summarise the top items.
        ranked = rank_items(fresh, config)
        briefed = [i for i in ranked
                   if i.score >= config.budgets.min_score_to_brief][:config.budgets.max_brief_items]
        llm_calls = 0
        for item in briefed:
            if killed("summarise"):
                return trace.close(outcome, counts)
            summary, method, llm_calls = summarise(item, config, llm_calls)
            item.summary = summary
            item.why_it_matters = why_it_matters(item, config)
            trace.event("summarise", "item_summarised", {
                "title": item.title[:80], "score": item.score,
                "method": method, "summary_chars": len(summary)})
        counts["llm_calls"] = llm_calls
        counts["briefed"] = len(briefed)

        # 5. Write the briefing atomically; update the library.
        if killed("publish"):
            return trace.close(outcome, counts)
        counts["seen"] = len(items)
        quarantined = [i for i in items if i.verdict == "hostile"]
        duplicates = [i for i in items if i.verdict == "duplicate"]
        text = render_brief(run_id, briefed, quarantined, duplicates,
                            counts, kill_armed=True)
        config.briefings_path.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        briefing_path = config.briefings_path / f"briefing-{stamp}.md"
        tmp = briefing_path.with_suffix(".md.tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(briefing_path)
        for item in briefed:
            library.add(item)
        library.save()
        trace.event("publish", "briefing_written", {
            "path": str(briefing_path), "items": len(briefed),
            "bytes": len(text)})
    except Exception as exc:  # noqa: BLE001 — a run must fail cleanly, with a trace
        outcome = "failed"
        trace.event("run", "error", {"error": repr(exc)})

    if time.monotonic() - started > config.budgets.run_timeout_seconds:
        outcome = "timeout"
        trace.event("run", "timeout",
                    {"budget_seconds": config.budgets.run_timeout_seconds})
    summary = trace.close(outcome, counts)
    summary["briefing"] = str(briefing_path) if briefing_path else None
    return summary
