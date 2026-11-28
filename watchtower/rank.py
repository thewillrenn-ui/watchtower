"""Relevance ranking: deterministic, explainable, no model required.

Score = topic keyword overlap (weighted) + recency bonus.
A suspicious item can never rank first (its score is capped), so a
poisoned item cannot buy its way to the top of the brief.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone

from .config import Config
from .items import Item


def _parse_date(value: str) -> datetime | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S%z",
                "%a, %d %b %Y %H:%M:%S %Z", "%a, %d %b %Y %H:%M:%S GMT"):
        try:
            dt = datetime.strptime(value.strip(), fmt)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _recency_bonus(published: str, now: datetime) -> float:
    dt = _parse_date(published)
    if dt is None:
        return 0.0
    age_days = max(0.0, (now - dt).total_seconds() / 86400.0)
    return 1.0 * math.exp(-age_days / 7.0)  # ~1.0 fresh, ~0.37 after a week


def score(item: Item, config: Config, now: datetime | None = None) -> float:
    now = now or datetime.now(timezone.utc)
    topic = config.topics.get(item.topic)
    text = f"{item.title}\n{item.content}".lower()
    keyword_score = 0.0
    if topic:
        for kw in topic.keywords:
            hits = len(re.findall(rf"\b{re.escape(kw)}\b", text))
            keyword_score += min(hits, 3) * topic.weight
    total = keyword_score + _recency_bonus(item.published, now)
    if item.verdict == "suspicious":
        total = min(total, 1.0)  # flagged items never top the brief
    return round(total, 2)


def rank(items: list[Item], config: Config) -> list[Item]:
    for item in items:
        item.score = score(item, config)
    return sorted(items, key=lambda i: (-i.score, i.title))
