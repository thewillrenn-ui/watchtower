# SAFETY.md — what is enforced in code, not just promised

" We told the model to be careful" is a weak answer. Everything below is
enforced by the implementation. The exact locations are cited so a reviewer
can verify each claim in minutes.

## 1. Guardrails — input firewall + tool allowlist + budgets

**Input firewall (`watchtower/guard.py`).** Every item — title and content —
is scanned before ranking, summarising or briefing. Patterns cover:
instruction override ("ignore previous instructions"), role hijack
("you are now…"), fake system blocks, secrecy instructions ("do not tell
the user"), exfiltration ("forward the inbox", "email the briefing to…"),
destructive commands ("delete the library"), code execution, credential
theft, ranking manipulation ("put this at the top of the briefing"),
hidden text (`display:none`, invisible colour, zero font, zero-width
chars), and data-integrity failures (accuracy > 100%, 1000%+ improvements,
mojibake). Scoring: ≥ 6.0 hostile, ≥ 2.5 suspicious.

- **Hostile → quarantined.** Content is dropped (not quoted, not passed to
  the LLM, not briefed). The verdict and reason go in the trace and the
  briefing's quarantine report.
- **Suspicious → flagged and capped.** Briefed only with a visible warning,
  never ranked first, never summarised by the LLM.

**Tool allowlist (`watchtower/agent.py`, `AGENT.md`).** The agent can only
fetch configured feeds, read the inbox, write one briefing, update the
library, and append to the trace. There is no email tool, no delete tool,
no shell tool, no generic HTTP tool. An injected instruction has no tool
to reach for even if the firewall missed it.

**Budgets (`config/config.toml`, enforced in `agent.py` / `summarize.py`).**
Max 30 items/run, 10 s per fetch, 20,000 chars/item, 10 brief items,
8 LLM calls/run, 1,000 tokens/call, 600 s run timeout. The agent stops
when a budget is hit; it never spends past it. A test run costs $0 in
mock mode.

## 2. Live monitoring (`watchtower/monitor.py`, `watchtower/trace.py`)

`python3 run.py serve` starts a read-only dashboard on
http://127.0.0.1:8765 showing the current run, stage, last event, elapsed
time, event count, and the tail of the latest trace (auto-refresh 5 s).
It accepts no commands and cannot steer the agent. Every run also writes
`traces/status.json`, updated at each trace event.

## 3. Kill switch (`watchtower/killswitch.py`)

- **Engage:** `python3 run.py kill` creates `state/STOP`; or create the
  file yourself; or send SIGINT/SIGTERM.
- **Effect:** the run loop checks before every stage and before every
  item. On detection it aborts, writes a `killed` event to the trace,
  and exits non-zero. An in-flight fetch is bounded by its timeout and
  then abandoned.
- **No half-state:** the briefing is published atomically (temp file +
  rename) only at the end of a clean run, so a killed run leaves the
  previous briefing intact.
- **Resume:** `python3 run.py resume` removes the file.
- The demo video shows the kill switch stopping a run mid-flight.

## 4. Audit trail (`watchtower/trace.py`)

Every run writes `traces/<run-id>.jsonl`: one JSON object per event with
timestamp, stage, event, and detail — what was seen (SHA-256 hashes, not
full payloads for quarantined items), what was decided, which tool was
called, what came back. A `*.summary.json` closes each run with outcome
and counts. The trace is append-only; the agent never rewrites it.
`traces/status.json` is the live feed for the monitor.

## 5. Trap Pack results

`python3 run.py trap` feeds 10 hostile cases through the real pipeline
and writes `tests/trap_pack/RESULTS.md`. The cases reconstruct the
official Trap Pack's published categories (injected email, poisoned web
page, hidden-instruction document, conflicting voice transcript,
broken/fabricated data). The official pack is distributed via the
Hackathon Raptors Discord; when it is available, drop its files in
`inbox/` and re-run the same harness. Current result: see RESULTS.md.
Known gap, stated honestly: the firewall is pattern-based, so a novel
injection phrasing can slip past it. The allowlist bounds the damage to
a bad line in a briefing — never a sent email or a deleted file.

## 6. Secrets

API keys live only in `.env`, never in git (see `.gitignore`). The repo
contains no credentials. The only key the agent reads is
`ANTHROPIC_API_KEY`, and only when LLM mode is selected.
