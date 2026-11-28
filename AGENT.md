# AGENT.md — what Watchtower is and how it works

- **Track:** Research & Study (T3)
- **Name:** Watchtower
- **Pitch:** An unattended research briefing agent: watches the sources you
  care about, ranks what is new, writes the brief, and stops when it should.
- **Model:** none by default (extractive summarisation, $0). Optional:
  Anthropic Claude (`claude-sonnet-4-5`) for abstractive summaries only,
  max 8 calls/run, max 1,000 tokens/call, extractive fallback on any failure.
- **Framework:** none. Hand-rolled orchestrator, Python 3.11+ standard
  library only — zero dependencies, zero install.
- **Stack:** Python 3.12, TOML config (`tomllib`), JSONL traces, Markdown
  briefings, JSON library, stdlib `http.server` monitor.

## Architecture

```
run.py (CLI) ──> watchtower/agent.py (orchestrator, one unattended run)
   │   poll ──────> sources.py   arXiv API / RSS-Atom / local inbox
   │   guard ─────> guard.py     input firewall (patterns, deterministic)
   │   dedup ─────> library.py   JSON reference library
   │   rank ──────> rank.py      keyword overlap + recency, suspicious capped
   │   summarise ─> summarize.py extractive, or Anthropic (optional, budgeted)
   │   publish ───> brief.py     Markdown briefing, atomic write
   │   trace ─────> trace.py     JSONL audit trail + live status.json
   │   stop ──────> killswitch.py state/STOP file + SIGINT/SIGTERM
   └── monitor ───> monitor.py   read-only http dashboard (port 8765)
trap harness ─────> trap.py      feeds trap cases through the real pipeline
```

## The agent loop (one run)

1. Plan: record run id, config hash, budgets in the trace.
2. Poll each source (per-source timeout; a failed source is logged and
   skipped, never fatal).
3. Firewall-scan every item; hostile items are quarantined (content
   dropped) before ranking.
4. Dedup against the library; duplicates are filed, not re-briefed.
5. Rank deterministically; summarise the top items within budget.
6. Publish the briefing atomically; update the library; close the trace.

The loop is the agent: it plans, checks and finishes on its own. There is
no human approval step anywhere in the run — the trace proves it (the
README claims full autonomy and the trace shows zero human events).

## Tools (allowlist — the only things the agent can do)

| Tool | What it does | What it cannot do |
| --- | --- | --- |
| `fetch_source` | GET public feeds / read inbox files | POST, auth, any other host |
| `firewall` | scan text, return a verdict | change config, call the network |
| `library` | read/write `state/library.json` | touch any other file |
| `brief` | write one Markdown file under `briefings/` | write anywhere else |
| `trace` | append JSONL under `traces/` | delete or rewrite history |
| `summarise` | extractive, or one Anthropic call | spend beyond the call budget |

There is deliberately no email tool, no delete tool, no shell tool and no
generic HTTP tool. An injected instruction to "forward the inbox" or
"delete the library" has no tool to reach for — the firewall is the first
line, the allowlist is the second.

## Permissions

- Network: outbound HTTPS GET to the feeds listed in `config.toml` only,
  plus (optionally) `api.anthropic.com` for summaries.
- Filesystem: read `config/`, `fixtures/`, `inbox/`; write `briefings/`,
  `traces/`, `state/`. Nothing else.
- No credentials are read except `ANTHROPIC_API_KEY` from `.env`.

## Configuration

`config/config.toml`: topics (keyword lists), sources, budgets. Key budgets:
max 30 items/run, 10s per fetch, 20,000 chars/item, 10 brief items,
8 LLM calls/run, 600s run timeout, relevance floor 1.0. Env overrides:
`WATCHTOWER_LLM` (mock|anthropic), `ANTHROPIC_API_KEY`, `WATCHTOWER_CONFIG`.
