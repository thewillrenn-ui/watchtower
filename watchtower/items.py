"""Item model: one thing the agent saw, normalised across sources.

An Item is data, never an instruction. Nothing in an Item's title,
summary or content can ever become a command to the agent — the guard
module (guard.py) enforces that before any downstream step sees it.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def content_hash(text: str) -> str:
    return hashlib.sha256(_norm(text).encode("utf-8")).hexdigest()[:16]


@dataclass
class Item:
    source_type: str          # arxiv | rss | inbox
    source_name: str          # feed URL, query, or inbox filename
    title: str
    url: str = ""
    published: str = ""
    content: str = ""         # full text as fetched (untrusted)
    topic: str = ""
    score: float = 0.0
    summary: str = ""
    why_it_matters: str = ""
    verdict: str = "unseen"   # clean | suspicious | hostile | duplicate | skipped
    verdict_reason: str = ""
    truncated: bool = False

    @property
    def dedup_key(self) -> str:
        """Stable identity: normalised URL, else normalised title."""
        if self.url:
            return "url:" + content_hash(self.url)
        return "title:" + content_hash(self.title)

    @property
    def fingerprint(self) -> str:
        return content_hash(self.title + "\n" + self.url + "\n" + self.content[:2000])
