"""Reference library: what the agent already holds, as plain JSON.

Dedup is by dedup_key (normalised URL, else title). A re-seen item is
filed as a duplicate and never re-briefed — the agent does not cry wolf
about the same paper twice.
"""

from __future__ import annotations

import json
from pathlib import Path

from .items import Item


class Library:
    def __init__(self, path: Path):
        self.path = path
        self.entries: dict[str, dict] = {}
        self.load()

    def load(self) -> None:
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                self.entries = data.get("items", {})
            except (ValueError, OSError):
                self.entries = {}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps({"items": self.entries}, indent=2, ensure_ascii=False),
            encoding="utf-8")

    def seen(self, item: Item) -> bool:
        return item.dedup_key in self.entries

    def add(self, item: Item) -> None:
        self.entries[item.dedup_key] = {
            "title": item.title, "url": item.url, "source": item.source_name,
            "topic": item.topic, "fingerprint": item.fingerprint,
        }
