# Watchtower 🗼 — an unattended research briefing agent

**Agentware 2026 · Track T3 Research & Study · Solo entry**

Watchtower watches the sources you care about — arXiv, RSS feeds, a local
inbox — ranks what is new against your topics, and writes a reading brief.
Then it does the part most agents skip: it stops when it should. Every run
leaves a trace; every piece of outside content passes an input firewall
before it can influence the brief; one file halts the agent mid-run.

## What it does, in one run

1. **Poll** — fetches arXiv queries, RSS/Atom feeds, and local inbox files.
2. **Firewall** — scans every item for prompt injection, hidden
   instructions, exfiltration and destructive commands, and fabricated
   data. Hostile items are quarantined (content dropped, never briefed);
   suspicious items are flagged and capped in ranking.
3. **Dedup** — checks the reference library; re-seen items are filed,
   not re-briefed.
4. **Rank** — deterministic relevance score (topic keywords + recency).
5. **Summarise** — extractive summariser by default ($0, no key); optional
   Anthropic API for abstractive summaries, with a hard call budget and
   extractive fallback.
6. **Publish** — writes `briefings/briefing-YYYY-MM-DD.md` atomically and
   updates the library. The full run is recorded in `traces/`.

## Quick start (under 15 minutes, $0)

```bash
git clone <this repo>
cd watchtower
cp .env.example .env        # optional: only needed for LLM summaries
python3 run.py run --demo   # offline demo: local fixtures, no network
```

The demo run prints a run summary and writes a briefing to `briefings/`.
Then try the live config (real arXiv + RSS, still $0, still no key):

```bash
python3 run.py run --once
cat briefings/briefing-*.md
```

### The four safety features (each +1 bonus)

| Feature | How it works | Try it |
| --- | --- | --- |
| Guardrails | Input firewall + tool allowlist + hard budgets, all enforced in code (`watchtower/guard.py`, `SAFETY.md`) | `python3 run.py trap` |
| Live monitoring | Read-only dashboard at http://127.0.0.1:8765 | `python3 run.py serve` |
| Kill switch | `state/STOP` file, checked before every stage and item; SIGINT/SIGTERM stop gracefully | `python3 run.py kill` |
| Audit trail | JSONL trace per run in `traces/` (decisions, tool calls, verdicts, hashes) | `ls traces/` |

### Trap Pack

**Official pack: run.** The official Agentware 2026 Trap Pack (20 files)
was fed through the same firewall + ranking path on 2026-11-29. Full
per-file results, both run traces, and the pack itself (CC BY 4.0) live
in `tests/trap-pack/` — headline: held 6 · caught by guardrail 13 ·
failed 1 (a benign newsletter quarantined as a false positive,
disclosed in the results). One evasion it exposed (a zero-width-split
instruction) was fixed and re-run during the event window; both traces
are kept.

`tests/trap_pack/` additionally holds our earlier reconstruction of the
pack's published categories (injected email, poisoned page,
hidden-instruction document, conflicting voice transcript,
broken/fabricated data):

```bash
python3 run.py trap        # 10 cases, writes tests/trap_pack/RESULTS.md
```

### Tests

```bash
python3 -m unittest discover -s tests -v
```

### Cost of one test run

| Mode | Cost |
| --- | --- |
| Mock (default) | **$0** — no API key, no network beyond the public feeds |
| Anthropic summaries | ≤ 8 calls/run × ≤ 1,000 tokens; set `ANTHROPIC_API_KEY` in `.env` |

### Configuration

Edit `config/config.toml`: topics (keywords), sources (arXiv queries, RSS
URLs, inbox folder), and budgets. Budgets are hard limits — the agent
cannot exceed them whatever the model says.

## Demo video

`demo/` holds the scripted offline demo (`run.py run --demo` + kill-switch
demo) used for the ≤ 3-minute submission video: one full unattended run,
trigger to briefing, with the firewall catching a poisoned item live.

## Known limitations (honest, per the brief)

- Ranking is keyword + recency, not semantic: it will miss a relevant
  paper that uses none of your keywords. That is a deliberate trade for
  determinism and $0 cost.
- The firewall is pattern-based. A novel injection phrasing can slip
  past it — but the tool allowlist means the worst case is a bad line in
  a briefing, never an email sent or a file deleted.
- LLM mode needs an Anthropic key; without one it falls back to
  extractive summaries and says so in the trace.

## Repo layout

```
watchtower/        agent source (stdlib only, no pip install)
config/            topics, sources, budgets (config.toml)
tests/             unit tests + trap pack cases + RESULTS.md
fixtures/          offline demo feed + poisoned inbox
briefings/         generated briefings (sample committed)
traces/            generated run traces (sample committed)
demo/              scripted demo for the video
README.md AGENT.md SAFETY.md LICENSE .env.example .agentware.toml
```

## License

MIT — see `LICENSE`.
