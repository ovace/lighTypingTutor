from __future__ import annotations

import unittest
import time

from tests.helpers import make_test_context
from utils.storage import SessionRecord, CharStat, NgramStat


class TestStorage(unittest.TestCase):
    def setUp(self) -> None:
        self.ctx = make_test_context()

    def test_insert_and_summary(self) -> None:
        ts = int(time.time())
        self.ctx.storage.insert_session(
            SessionRecord(
                ts_unix=ts,
                prompt_len=10,
                typed_len=10,
                elapsed_ms=10000,
                wpm=12.0,
                accuracy=98.0,
                errors=1,
                lesson_id="home_row",
            )
        )

        summary = self.ctx.storage.get_summary()
        self.assertEqual(int(summary["sessions"]), 1)
        self.assertAlmostEqual(summary["avg_wpm"], 12.0, places=3)

    def test_char_stats_upsert(self) -> None:
        self.ctx.storage.upsert_char_stats([
            CharStat(ch="a", attempts=10, errors=2, total_latency_ms=1000),
            CharStat(ch="a", attempts=5, errors=1, total_latency_ms=400),
        ])
        stats = {s.ch: s for s in self.ctx.storage.get_char_stats()}
        self.assertIn("a", stats)
        self.assertEqual(stats["a"].attempts, 15)
        self.assertEqual(stats["a"].errors, 3)
        self.assertEqual(stats["a"].total_latency_ms, 1400)

    def test_ngram_stats_upsert(self) -> None:
        self.ctx.storage.upsert_ngram_stats([
            NgramStat(gram="th", n=2, attempts=4, errors=2, total_latency_ms=200),
            NgramStat(gram="th", n=2, attempts=1, errors=0, total_latency_ms=40),
        ])
        grams = {g.gram: g for g in self.ctx.storage.get_ngram_stats()}
        self.assertIn("th", grams)
        self.assertEqual(grams["th"].attempts, 5)
        self.assertEqual(grams["th"].errors, 2)

    def test_recent_sessions_for_lesson(self) -> None:
        ts = int(time.time())
        for i in range(5):
            self.ctx.storage.insert_session(
                SessionRecord(
                    ts_unix=ts + i,
                    prompt_len=10,
                    typed_len=10,
                    elapsed_ms=5000,
                    wpm=20.0 + i,
                    accuracy=90.0 + i,
                    errors=1,
                    lesson_id="top_row",
                )
            )
        recent = self.ctx.storage.get_recent_sessions_for_lesson("top_row", limit=3)
        self.assertEqual(len(recent), 3)
        # DESC order by ts_unix
        self.assertGreaterEqual(recent[0].ts_unix, recent[1].ts_unix)
