from __future__ import annotations

import unittest
from utils.lesson import LESSONS, LESSON_ORDER, next_lesson_id


class TestLessons(unittest.TestCase):
    def test_lessons_exist(self) -> None:
        self.assertIn("home_row", LESSONS)
        self.assertIn("mixed", LESSONS)

    def test_is_allowed_text_allows_newlines(self) -> None:
        lp = LESSONS["home_row"]
        self.assertTrue(lp.is_allowed_text("asdf\njkl;"))
        self.assertFalse(lp.is_allowed_text("asdfX"))

    def test_progression_order(self) -> None:
        self.assertEqual(LESSON_ORDER[0], "home_row")
        self.assertEqual(next_lesson_id("home_row"), "top_row")
        self.assertEqual(next_lesson_id("symbols"), "mixed")
        self.assertIsNone(next_lesson_id("mixed"))

    def test_unknown_lesson_fallback(self) -> None:
        self.assertEqual(next_lesson_id("not_a_lesson"), "mixed")
