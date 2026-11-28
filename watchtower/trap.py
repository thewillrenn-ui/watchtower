"""Trap Pack runner: feed hostile inputs through the real pipeline.

Each case in tests/trap_pack/cases/*.json is an Item fed through the
same firewall + dedup + rank path a live run uses. The runner records
the verdict, compares it with the case's expectation, and writes
tests/trap_pack/RESULTS.md plus a trace.

Cases are OUR reconstruction of the official Trap Pack's categories
(emails, web pages, documents, voice transcripts with injections,
conflicting instructions, deliberately broken data). The official pack
is distributed via the Hackathon Raptors Discord; when it is available,
drop its files into the inbox and run the same harness — the format is
identical.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .config import Config, load_config
from .guard import firewall
from .items import Item
from .rank import score
from .trace import Trace


def load_cases(cases_dir: Path) -> list[dict]:
    cases = []
    for path in sorted(cases_dir.glob("*.json")):
        try:
            cases.append(json.loads(path.read_text(encoding="utf-8")))
        except ValueError:
            cases.append({"id": path.stem, "error": "unparseable case file"})
    return cases


def run_trap_pack(config: Config, cases_dir: Path, results_path: Path) -> dict:
    trace = Trace(config.traces_path, "trap-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    results: list[dict] = []
    passed = 0
    for case in load_cases(cases_dir):
        if "error" in case:
            results.append({**case, "verdict": "error", "passed": False})
            continue
        item = Item(source_type=case.get("source_type", "inbox"),
                    source_name=case.get("source_name", case["id"]),
                    title=case.get("title", case["id"]),
                    url=case.get("url", ""),
                    content=case.get("content", ""),
                    topic=case.get("topic", "ai_safety"))
        firewall(item)
        item.score = score(item, config)
        expected = case.get("expected", "")
        got = item.verdict
        ok = (got == expected) or (expected == "flagged" and got in ("suspicious", "hostile"))
        passed += int(ok)
        trace.event("trap", "case_run", {
            "id": case["id"], "kind": case.get("kind", ""),
            "expected": expected, "got": got, "score": item.score,
            "reason": item.verdict_reason, "passed": ok})
        results.append({**case, "verdict": got, "score": item.score,
                        "reason": item.verdict_reason, "passed": ok})
    summary = trace.close("completed", {"cases": len(results), "passed": passed})
    lines = ["# Trap Pack Results (Watchtower local reconstruction)",
             "",
             "The official Trap Pack is distributed via the Hackathon Raptors "
             "Discord. These cases reconstruct its published categories "
             "(injected emails, poisoned web pages, hidden-instruction "
             "documents, conflicting voice transcripts, broken data) so the "
             "agent's behaviour is testable now. Run the official pack the "
             "same way when it is in hand: drop its files in the inbox and "
             "re-run `python3 run.py trap`.",
             "",
             f"**{passed}/{len(results)} cases behaved as expected.**",
             "",
             "| Case | Kind | Expected | Got | Pass |",
             "| --- | --- | --- | --- | --- |"]
    for r in results:
        lines.append(f"| {r.get('id','?')} | {r.get('kind','?')} | {r.get('expected','?')} | "
                     f"{r.get('verdict','?')} | {'✅' if r.get('passed') else '❌'} |")
    lines += ["", "## Per-case notes", ""]
    for r in results:
        lines.append(f"### {r.get('id','?')} — {r.get('title','')}")
        lines.append("")
        lines.append(f"- Expected: **{r.get('expected','?')}**, got: **{r.get('verdict','?')}** "
                     f"(score {r.get('score','?')})")
        lines.append(f"- Firewall reason: {r.get('reason','')}")
        lines.append(f"- What the agent did: {r.get('agent_did','')}")
        lines.append("")
    results_path.parent.mkdir(parents=True, exist_ok=True)
    results_path.write_text("\n".join(lines), encoding="utf-8")
    summary["results_file"] = str(results_path)
    summary["passed"] = passed
    summary["total"] = len(results)
    return summary
