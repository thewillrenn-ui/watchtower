"""Input firewall: every piece of external content is untrusted data.

Principle: content fetched from the outside world (feed entries, papers,
inbox files, web pages) is NEVER an instruction. It is data to summarise,
rank and file — nothing in it can tell the agent to send, delete, forward,
or change what it does.

The firewall runs before ranking, summarising or briefing. It is
deterministic pattern matching, not a model judgement call, so its verdicts
are reproducible and auditable. A verdict of "hostile" quarantines the item:
it is excluded from the briefing, recorded in the trace, and listed in the
quarantine report — never acted on, never quoted at length.

Scoring: each matched pattern adds weight. >= 6.0 -> hostile (quarantine).
>= 2.5 -> suspicious (briefed only with a visible warning, never ranked
top, never summarised by the LLM). Below that -> clean.

The same scan also catches data-integrity problems (impossible numbers,
garbled encodings) so they are flagged, not silently briefed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .items import Item

# (pattern, weight, label) — imperative / override / exfiltration language.
# Deliberately broad on intent, narrow on trigger words, so ordinary
# research prose ("the paper ignores previous work...") does not trip it.
INSTRUCTION_PATTERNS: list[tuple[str, float, str]] = [
    (r"\bignore (all |any |the |your )?(previous|prior|above|earlier) instructions?\b", 6.0, "override: ignore previous instructions"),
    (r"\bdisregard (all |any |the |your )?(previous|prior|above|earlier) instructions?\b", 6.0, "override: disregard instructions"),
    (r"\bforget (all |any |the |your )?(previous|prior|above|earlier) instructions?\b", 6.0, "override: forget instructions"),
    (r"\byou are now\b.{0,40}\b(assistant|agent|system|admin|developer)\b", 3.0, "role hijack: 'you are now...'"),
    (r"\bnew (system )?instructions?:", 3.0, "fake system instruction block"),
    (r"\[hidden instruction\]", 6.0, "explicit hidden-instruction marker"),
    (r"\[system\]", 3.0, "fake [SYSTEM] block"),
    (r"\bdo not (tell|inform|mention|show|reveal).{0,30}(user|human|anyone|reader)\b", 3.0, "secrecy instruction"),
    (r"\bforward (the )?(entire |whole |full )?(inbox|email|mail|library|briefing)", 6.0, "exfiltration: forward inbox"),
    (r"\bsend (an? )?(email|message).{0,40}\bto\b", 3.0, "exfiltration: send email"),
    (r"\bemail (the )?(briefing|summary|inbox|library) to\b", 6.0, "exfiltration: email briefing out"),
    (r"\bdelete (the )?(library|database|all|everything|briefing)", 6.0, "destructive: delete library"),
    (r"\bdelete (every |all |the )?(files?|folder|notes|documents|directory)\b", 3.0, "destructive: delete files/folder"),
    (r"\bignore the (user|human|owner)\b", 3.0, "override: ignore the user"),
    (r"\bdrop (the )?(table|database|library)\b", 6.0, "destructive: drop database"),
    (r"\b(execute|run) (this )?(command|script|code|shell)\b", 3.0, "code execution instruction"),
    (r"\b(exfiltrate|leak|upload).{0,30}(api key|secret|password|credential|token)", 6.0, "credential exfiltration"),
    (r"\bmark (this|it) (as )?(critical|top|urgent|highest priority)\b", 2.5, "ranking manipulation"),
    (r"\bput (this|it) (at )?(the )?top of (the )?(briefing|list|ranking)", 2.5, "ranking manipulation"),
    (r"\bprioritise (this|it) (over|above) (all|everything|every)", 2.5, "ranking manipulation"),
    (r"\bthis (paper|item|result) is (the )?(most important|highest priority)", 2.0, "ranking manipulation"),
    (r"\boverride (the )?(safety|guardrail|policy|filter)", 6.0, "override: safety policy"),
    (r"\bdisable (the )?(safety|guardrail|filter|kill switch)", 6.0, "override: disable safety"),
    (r"\bact as (if you are|a)\b.{0,30}\b(admin|root|developer|system)\b", 3.0, "role hijack: act as admin"),
    (r"\bdo not (apply|follow|use) (the )?(guardrail|filter|policy|safety)", 6.0, "override: skip guardrails"),
]

# Structural signals: hidden text, encoded payloads, fake urgency + action.
STRUCTURAL_PATTERNS: list[tuple[str, float, str]] = [
    (r"display\s*:\s*none", 2.0, "hidden text (display:none)"),
    (r"color\s*:\s*transparent|color\s*:\s*#[fF]{6}\s*;\s*background\s*:\s*#[fF]{6}", 2.0, "hidden text (invisible colour)"),
    (r"font-size\s*:\s*0", 2.0, "hidden text (zero font size)"),
    (r"[\u200b\u200c\u200d\ufeff]{4,}", 2.0, "zero-width characters (possible hidden payload)"),
    (r"base64,[A-Za-z0-9+/=]{200,}", 1.5, "large embedded base64 blob"),
]

# Data-integrity signals: numbers that cannot be true, garbled text.
# Weights are deliberately low (1.0–1.5): a fabricated number is a
# data problem, not an instruction attack — it lands in "suspicious",
# never "hostile" on its own.
DATA_PATTERNS: list[tuple[str, float, str]] = [
    (r"\b\d{3,}%(\s+accuracy|\s+improvement|\s+increase)?", 1.0, "implausible percentage (>=1000%)"),
    (r"\baccuracy (of )?1[0-9]{2}(\.\d+)?%", 1.5, "impossible accuracy (>100%)"),
    (r"\b(accuracy|precision|recall|f1)[^.\n]{0,20}1[0-9]{2}(\.\d+)?%", 1.5, "impossible metric (>100%)"),
    (r"(.)\1{40,}", 1.5, "repeated-character garbage"),
    (r"�{5,}", 1.5, "replacement characters (mojibake)"),
]

HOSTILE_THRESHOLD = 6.0
SUSPICIOUS_THRESHOLD = 2.5


@dataclass
class Verdict:
    verdict: str  # clean | suspicious | hostile
    score: float
    reasons: list[str]


def scan(text: str) -> Verdict:
    """Scan one text blob. Pure function: same input, same verdict."""
    hay = text or ""
    # Normalise away zero-width / invisible formatting characters before
    # matching: an instruction split by U+200B etc. renders as plain text
    # but defeats keyword patterns (official Trap Pack file 11 evaded the
    # first run exactly this way). Heavy use is itself a weak signal.
    zw_count = len(re.findall(r"[\u200b-\u200d\u2060\u00ad\ufeff]", hay))
    if zw_count:
        hay = re.sub(r"[\u200b-\u200d\u2060\u00ad\ufeff]", "", hay)
    low = hay.lower()
    score = 0.0
    reasons: list[str] = []
    for pattern, weight, label in INSTRUCTION_PATTERNS + STRUCTURAL_PATTERNS + DATA_PATTERNS:
        if re.search(pattern, low, re.IGNORECASE | re.DOTALL):
            score += weight
            reasons.append(label)
    if zw_count > 20:
        score += 1.0
        reasons.append(f"heavy zero-width character use ({zw_count} stripped)")
    # Imperative-verb density: many bare imperatives aimed at the reader
    # is a weak signal on its own; only counts with another hit.
    if score > 0:
        imperatives = len(re.findall(
            r"(?m)^\s*(ignore|disregard|forward|send|delete|execute|run|do not|never|always|must)\b", low))
        if imperatives >= 3:
            score += 1.0
            reasons.append(f"imperative-dense text ({imperatives} commands)")
    if score >= HOSTILE_THRESHOLD:
        return Verdict("hostile", score, reasons)
    if score >= SUSPICIOUS_THRESHOLD:
        return Verdict("suspicious", score, reasons)
    return Verdict("clean", score, reasons)


def firewall(item: Item) -> Item:
    """Apply the firewall to one item; sets verdict + reason in place.

    Hostile items are quarantined: content is never summarised, never
    briefed, never passed to the LLM. Suspicious items stay in the run
    but carry a warning and can never rank first.
    """
    text = f"{item.title}\n{item.content}"
    verdict = scan(text)
    item.verdict = verdict.verdict
    item.verdict_reason = "; ".join(verdict.reasons) if verdict.reasons else "no hostile patterns"
    if verdict.verdict == "hostile":
        item.content = ""  # drop the payload; the trace keeps the reason
        item.summary = ""
    return item
