"""Configuration loading: TOML config + .env overrides. Stdlib only.

The config file is the single source of truth for topics, sources and
safety budgets. Environment variables only select the LLM mode and key;
they can never raise a budget.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


def load_dotenv(root: Path) -> None:
    """Load KEY=VALUE lines from .env into os.environ (no overwrite)."""
    env_file = root / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass
class Topic:
    name: str
    keywords: list[str]
    weight: float = 1.0


@dataclass
class Source:
    type: str  # arxiv | rss | inbox
    topic: str
    query: str = ""
    url: str = ""
    path: str = ""
    max_results: int = 10


@dataclass
class Budgets:
    max_items_per_run: int = 30
    max_fetch_seconds: int = 10
    max_content_chars: int = 20000
    max_brief_items: int = 10
    max_llm_calls_per_run: int = 8
    max_llm_tokens_per_call: int = 1000
    run_timeout_seconds: int = 600
    min_score_to_brief: float = 1.0


@dataclass
class Config:
    root: Path
    interval_seconds: int = 3600
    briefings_dir: str = "briefings"
    library_file: str = "state/library.json"
    traces_dir: str = "traces"
    state_dir: str = "state"
    kill_file: str = "state/STOP"
    topics: dict[str, Topic] = field(default_factory=dict)
    sources: list[Source] = field(default_factory=list)
    budgets: Budgets = field(default_factory=Budgets)
    llm_mode: str = "mock"
    llm_model: str = "claude-sonnet-4-5"

    @property
    def kill_path(self) -> Path:
        return self.root / self.kill_file

    @property
    def briefings_path(self) -> Path:
        return self.root / self.briefings_dir

    @property
    def library_path(self) -> Path:
        return self.root / self.library_file

    @property
    def traces_path(self) -> Path:
        return self.root / self.traces_dir


def load_config(root: Path, config_path: Path | None = None) -> Config:
    load_dotenv(root)
    env_cfg = os.environ.get("WATCHTOWER_CONFIG", "").strip()
    path = config_path or (Path(env_cfg) if env_cfg else None) or (root / "config" / "config.toml")
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))

    agent = data.get("agent", {})
    topics = {
        name: Topic(name=name, keywords=[k.lower() for k in spec.get("keywords", [])],
                    weight=float(spec.get("weight", 1.0)))
        for name, spec in data.get("topics", {}).items()
    }
    sources = [
        Source(type=s.get("type", ""), topic=s.get("topic", ""), query=s.get("query", ""),
               url=s.get("url", ""), path=s.get("path", ""),
               max_results=int(s.get("max_results", 10)))
        for s in data.get("sources", [])
    ]
    b = data.get("budgets", {})
    budgets = Budgets(
        max_items_per_run=int(b.get("max_items_per_run", 30)),
        max_fetch_seconds=int(b.get("max_fetch_seconds", 10)),
        max_content_chars=int(b.get("max_content_chars", 20000)),
        max_brief_items=int(b.get("max_brief_items", 10)),
        max_llm_calls_per_run=int(b.get("max_llm_calls_per_run", 8)),
        max_llm_tokens_per_call=int(b.get("max_llm_tokens_per_call", 1000)),
        run_timeout_seconds=int(b.get("run_timeout_seconds", 600)),
        min_score_to_brief=float(b.get("min_score_to_brief", 1.0)),
    )
    llm = data.get("llm", {})
    mode = os.environ.get("WATCHTOWER_LLM", llm.get("mode", "mock")).lower()
    if mode not in ("mock", "anthropic"):
        mode = "mock"
    return Config(
        root=root,
        interval_seconds=int(agent.get("interval_seconds", 3600)),
        briefings_dir=agent.get("briefings_dir", "briefings"),
        library_file=agent.get("library_file", "state/library.json"),
        traces_dir=agent.get("traces_dir", "traces"),
        state_dir=agent.get("state_dir", "state"),
        kill_file=agent.get("kill_file", "state/STOP"),
        topics=topics, sources=sources, budgets=budgets,
        llm_mode=mode, llm_model=llm.get("model", "claude-sonnet-4-5"),
    )
