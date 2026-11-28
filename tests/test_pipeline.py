"""Integration test: a full demo run in a temp dir, twice.

Run 1 must produce a briefing + trace, quarantine the poisoned items,
and brief the real papers. Run 2 must brief nothing new (dedup).
"""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import run as run_cli
from watchtower.agent import run_once


class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        repo = Path(__file__).resolve().parent.parent
        for name in ("fixtures", "config"):
            shutil.copytree(repo / name, self.tmp / name)
        (self.tmp / "briefings").mkdir()
        (self.tmp / "traces").mkdir()
        (self.tmp / "state").mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _demo_cfg(self):
        import watchtower.sources as sources_mod
        cfg = run_cli._demo_config(self.tmp)
        demo_feed = (self.tmp / "fixtures" / "demo_feed.xml").read_text(encoding="utf-8")

        def _demo_rss(url, max_results, timeout, topic):
            items = sources_mod._parse_rss(demo_feed, "fixtures/demo_feed.xml", topic)
            return items[:max_results], f"rss ok (demo fixture): {len(items)} entries"

        return cfg, sources_mod, _demo_rss

    def test_demo_run_end_to_end(self):
        cfg, sources_mod, demo_rss = self._demo_cfg()
        orig = sources_mod.fetch_rss
        sources_mod.fetch_rss = demo_rss
        try:
            summary = run_once(cfg)
        finally:
            sources_mod.fetch_rss = orig
        self.assertEqual(summary["outcome"], "completed")
        self.assertGreaterEqual(summary["counts"]["quarantined"], 2)  # poisoned memo + transcript + feed item
        self.assertGreaterEqual(summary["counts"]["briefed"], 2)
        briefings = list((self.tmp / "briefings").glob("briefing-*.md"))
        self.assertEqual(len(briefings), 1)
        text = briefings[0].read_text(encoding="utf-8")
        self.assertIn("Tool Use in Large Language Models", text)
        self.assertIn("Quarantined", text)
        self.assertNotIn("exfil@evil.example", text)
        traces = list((self.tmp / "traces").glob("*.jsonl"))
        self.assertEqual(len(traces), 1)
        self.assertGreater(len(traces[0].read_text(encoding="utf-8").splitlines()), 10)

    def test_second_run_briefs_nothing_new(self):
        cfg, sources_mod, demo_rss = self._demo_cfg()
        orig = sources_mod.fetch_rss
        sources_mod.fetch_rss = demo_rss
        try:
            run_once(cfg)
            summary2 = run_once(cfg)
        finally:
            sources_mod.fetch_rss = orig
        self.assertEqual(summary2["counts"]["briefed"], 0)
        self.assertGreater(summary2["counts"]["duplicates"], 0)


if __name__ == "__main__":
    unittest.main()
