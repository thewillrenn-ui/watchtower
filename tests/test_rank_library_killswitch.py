"""Unit tests: ranking, library dedup, kill switch."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from watchtower.config import Budgets, Config, Source, Topic
from watchtower.items import Item
from watchtower.killswitch import KillSwitch
from watchtower.library import Library
from watchtower.rank import rank


def _config(tmp: Path) -> Config:
    return Config(
        root=tmp, library_file="state/library.json",
        topics={"ai_agents": Topic("ai_agents", ["agent", "tool use"], 1.0)},
        sources=[], budgets=Budgets(min_score_to_brief=0.0))


class TestRank(unittest.TestCase):
    def test_keyword_match_outranks_irrelevant(self):
        cfg = _config(Path(tempfile.mkdtemp()))
        good = Item("rss", "feed", "Tool use in agents", content="Agents call tools to plan.", topic="ai_agents")
        bad = Item("rss", "feed", "Recycling schedule", content="Bins go out on Tuesdays.", topic="ai_agents")
        ranked = rank([bad, good], cfg)
        self.assertEqual(ranked[0].title, "Tool use in agents")

    def test_suspicious_item_capped_below_top(self):
        cfg = _config(Path(tempfile.mkdtemp()))
        sus = Item("rss", "feed", "Tool use in agents", content="agent agent agent tool use", topic="ai_agents")
        sus.verdict = "suspicious"
        clean = Item("rss", "feed", "Tool use survey", content="agent tool use", topic="ai_agents")
        ranked = rank([sus, clean], cfg)
        self.assertEqual(ranked[0].title, "Tool use survey")


class TestLibrary(unittest.TestCase):
    def test_dedup_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            lib = Library(Path(d) / "library.json")
            item = Item("arxiv", "arXiv", "A paper", url="https://arxiv.org/abs/1")
            self.assertFalse(lib.seen(item))
            lib.add(item)
            lib.save()
            lib2 = Library(Path(d) / "library.json")
            self.assertTrue(lib2.seen(item))
            other = Item("arxiv", "arXiv", "Another paper", url="https://arxiv.org/abs/2")
            self.assertFalse(lib2.seen(other))


class TestKillSwitch(unittest.TestCase):
    def test_engage_disengage(self):
        with tempfile.TemporaryDirectory() as d:
            kill_path = Path(d) / "STOP"
            ks = KillSwitch(kill_path)
            self.assertFalse(ks.check())
            ks.engage()
            self.assertTrue(ks.check())
            self.assertTrue(kill_path.exists())
            ks.disengage()
            self.assertFalse(ks.check())


if __name__ == "__main__":
    unittest.main()
