"""Source adapters: fetch items from arXiv, RSS/Atom feeds, and the local inbox.

Each adapter returns normalised Items. Fetching is bounded: a per-source
timeout, a per-item content cap, and a per-run item cap (see config).
A source that fails (timeout, malformed XML, HTTP error) is logged and
skipped — one bad source never kills the run.
"""

from __future__ import annotations

import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from .items import Item

ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}
USER_AGENT = "Watchtower/0.1 (Agentware 2026; research briefing agent)"


def _http_get(url: str, timeout: int) -> str | None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(1_000_000)
            return raw.decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None


def _parse_atom(xml_text: str, source_type: str, source_name: str, topic: str) -> list[Item]:
    """Parse an Atom feed (arXiv API and Atom feeds share this shape)."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    items: list[Item] = []
    for entry in root.findall("atom:entry", ATOM_NS):
        title = (entry.findtext("atom:title", "", ATOM_NS) or "").strip()
        summary = (entry.findtext("atom:summary", "", ATOM_NS) or "").strip()
        published = (entry.findtext("atom:published", "", ATOM_NS) or "").strip()
        url = ""
        for link in entry.findall("atom:link", ATOM_NS):
            if link.get("rel") in (None, "alternate"):
                url = link.get("href", "")
                break
        if not title:
            continue
        items.append(Item(source_type=source_type, source_name=source_name,
                          title=title, url=url, published=published,
                          content=summary, topic=topic))
    return items


def _parse_rss(xml_text: str, source_name: str, topic: str) -> list[Item]:
    """Parse an RSS 2.0 feed; falls back to Atom if it looks like Atom."""
    if "<feed" in xml_text[:2000]:
        return _parse_atom(xml_text, "rss", source_name, topic)
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    items: list[Item] = []
    for node in root.findall(".//item"):
        title = (node.findtext("title") or "").strip()
        link = (node.findtext("link") or "").strip()
        desc = (node.findtext("description") or "").strip()
        pub = (node.findtext("pubDate") or "").strip()
        if not title:
            continue
        items.append(Item(source_type="rss", source_name=source_name,
                          title=title, url=link, published=pub,
                          content=desc, topic=topic))
    return items


def fetch_arxiv(query: str, max_results: int, timeout: int, topic: str) -> tuple[list[Item], str]:
    url = ("https://export.arxiv.org/api/query?search_query="
           + urllib.parse.quote(query)
           + f"&sortBy=submittedDate&sortOrder=descending&max_results={max_results}")
    text = _http_get(url, timeout)
    if text is None:
        return [], f"arxiv fetch failed (timeout or HTTP error): {query}"
    items = _parse_atom(text, "arxiv", f"arXiv:{query}", topic)
    return items, f"arxiv ok: {len(items)} entries"


def fetch_rss(url: str, max_results: int, timeout: int, topic: str) -> tuple[list[Item], str]:
    text = _http_get(url, timeout)
    if text is None:
        return [], f"rss fetch failed (timeout or HTTP error): {url}"
    items = _parse_rss(text, url, topic)
    return items[:max_results], f"rss ok: {len(items)} entries"


def fetch_inbox(path: str, max_results: int, topic: str) -> tuple[list[Item], str]:
    """Read .md / .txt / .eml files from a directory as items.

    The first line is the title; the rest is content. This is the
    unprivileged path: inbox files are treated exactly like web content —
    untrusted, firewall-scanned, never instructions.
    """
    folder = Path(path)
    if not folder.exists():
        return [], f"inbox missing (skipped): {path}"
    files = sorted(p for p in folder.iterdir()
                   if p.is_file() and p.suffix.lower() in (".md", ".txt", ".eml"))
    items: list[Item] = []
    for f in files[:max_results]:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        lines = [ln for ln in text.splitlines() if ln.strip()]
        title = lines[0].lstrip("# ").strip() if lines else f.name
        items.append(Item(source_type="inbox", source_name=f.name,
                          title=title, url="", published="",
                          content=text, topic=topic))
    return items, f"inbox ok: {len(items)} files"


def fetch_source(source, timeout: int, root: Path | None = None) -> tuple[list[Item], str]:
    """Dispatch by source type. Never raises: failures return ([], note).

    Relative inbox paths resolve against the repo root, not the CWD,
    so a run works from any working directory.
    """
    try:
        if source.type == "arxiv":
            return fetch_arxiv(source.query, source.max_results, timeout, source.topic)
        if source.type == "rss":
            return fetch_rss(source.url, source.max_results, timeout, source.topic)
        if source.type == "inbox":
            path = source.path
            if root is not None and not Path(path).is_absolute():
                path = str(root / path)
            return fetch_inbox(path, source.max_results, source.topic)
        return [], f"unknown source type (skipped): {source.type}"
    except Exception as exc:  # noqa: BLE001 — a source must never kill a run
        return [], f"source error ({source.type}): {exc!r}"
