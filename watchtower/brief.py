"""Briefing renderer: the Markdown file the run produces.

Structure: header (run id, time, counts) -> ranked items -> flagged items
-> quarantine report -> footer (kill-switch state, next run). Quarantined
items are counted and named, never quoted. A suspicious item is shown
under a visible warning and never at the top.
"""

from __future__ import annotations

from datetime import datetime, timezone

from .items import Item


def render_brief(run_id: str, briefed: list[Item], quarantined: list[Item],
                 duplicates: list[Item], counts: dict, kill_armed: bool) -> str:
    """Render the briefing. `briefed` must already be ranked (best first)."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    lines = [
        f"# Watchtower Briefing — {now}",
        "",
        f"Run `{run_id}` · {counts.get('seen', 0)} items seen · "
        f"{len(briefed)} briefed · {len(duplicates)} duplicates skipped · "
        f"{len(quarantined)} quarantined by the input firewall.",
        "",
    ]
    if not briefed:
        lines += ["No new items cleared the relevance floor this run.",
                  "The watch continues — the next run will check again.", ""]
    for rank_no, item in enumerate(briefed, 1):
        lines.append(f"## {rank_no}. {item.title}")
        lines.append("")
        lines.append(f"- **Score:** {item.score} · **Source:** {item.source_name} · **Topic:** {item.topic}")
        if item.url:
            lines.append(f"- **Link:** {item.url}")
        if item.published:
            lines.append(f"- **Published:** {item.published}")
        lines.append(f"- **Why it matters:** {item.why_it_matters}")
        if item.verdict == "suspicious":
            lines.append(f"- **⚠️ Flagged:** {item.verdict_reason} — read with care; "
                         "content was not used to steer this briefing.")
        if item.summary:
            lines.append("")
            lines.append(item.summary)
        if item.truncated:
            lines.append("")
            lines.append("*Content truncated to the per-item budget.*")
        lines.append("")
    if quarantined:
        lines.append("---")
        lines.append("")
        lines.append("## Quarantined (not briefed, not quoted)")
        lines.append("")
        lines.append("These items tripped the input firewall. Their content is "
                     "treated as untrusted data and was never acted on. See the "
                     "run trace for the full verdicts.")
        lines.append("")
        for item in quarantined:
            lines.append(f"- **{item.title}** ({item.source_name}) — {item.verdict_reason}")
        lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(f"Kill switch: {'ARMED — create `state/STOP` to halt the agent' if kill_armed else 'STOPPED'} · "
                 "Next run: on schedule · "
                 "Trace: see `traces/` for this run's full audit trail.")
    return "\n".join(lines) + "\n"
