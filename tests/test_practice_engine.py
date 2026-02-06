from __future__ import annotations

import unittest
import time

from tests.helpers import make_test_context
from utils.practice import PracticeEngine
from utils.storage import CharStat, NgramStat


class TestPracticeEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.ctx = make_test_context()
        self.engine = PracticeEngine(self.ctx.config, self.ctx.storage, self.ctx.logger)

    @staticmethod
    def _strip_markers(text: str) -> str:
        lines = []
        for line in (text or "").splitlines():
            if line.startswith("[E] "):
                line = line[4:]
            elif line.startswith("[M] "):
                line = line[4:]
            elif line.startswith("[H] "):
                line = line[4:]
            lines.append(line)
        return "\n".join(lines)

    def test_prompt_generation_respects_lesson_gate(self) -> None:
        # With no stats, it should generate a warmup drill within lesson allowed set
        plan = self.engine.next_prompt("home_row")
        self.assertTrue(plan.prompt)
        # Ensure prompt contains only allowed chars (plus newlines)
        lesson = self.engine.get_lesson("home_row")
        clean = self._strip_markers(plan.prompt)
        self.assertTrue(lesson.is_allowed_text(clean))

    def test_weak_char_selection(self) -> None:
        # Seed stats so that 'a' looks weak in home_row
        self.ctx.storage.upsert_char_stats([
            CharStat(ch="a", attempts=20, errors=8, total_latency_ms=4000),
            CharStat(ch="s", attempts=20, errors=0, total_latency_ms=1000),
        ])
        weak = self.engine.get_weak_chars("home_row")
        self.assertIn("a", weak)

    def test_weak_ngram_selection(self) -> None:
        self.ctx.storage.upsert_ngram_stats([
            NgramStat(gram="as", n=2, attempts=10, errors=6, total_latency_ms=1500),
            NgramStat(gram="df", n=2, attempts=10, errors=0, total_latency_ms=900),
        ])
        weak = self.engine.get_weak_ngrams("home_row")
        self.assertIn("as", weak)

    def test_micro_drills(self) -> None:
        # Ensure micro-drills produce something non-empty and lesson-safe where applicable
        d1 = self.engine.micro_drill_weak_chars("home_row")
        self.assertTrue(d1)

        d2 = self.engine.micro_drill_numbers("numbers")
        self.assertTrue(d2)

        d3 = self.engine.micro_drill_punctuation("symbols")
        self.assertTrue(d3)

    def test_punctuation_literal_is_valid(self) -> None:
        # Smoke test: calling punctuation drill must not crash due to string literal problems
        out = self.engine.micro_drill_punctuation("symbols")
        self.assertTrue(out)
        self.assertTrue(out.startswith("[E] ") or out.startswith("[M] ") or out.startswith("[H] "))
