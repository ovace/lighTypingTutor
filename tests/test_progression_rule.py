from __future__ import annotations

import unittest
import time

from tests.helpers import make_test_context
from utils.lesson import next_lesson_id
from utils.storage import SessionRecord


def should_advance(storage, lesson_id: str, streak: int, min_acc: float, min_wpm: float) -> bool:
    recent = storage.get_recent_sessions_for_lesson(lesson_id, limit=streak)
    if len(recent) < streak:
        return False
    for s in recent:
        if s.accuracy < min_acc:
            return False
        if min_wpm > 0.0 and s.wpm < min_wpm:
            return False
    return next_lesson_id(lesson_id) is not None


class TestProgressionRule(unittest.TestCase):
    def setUp(self) -> None:
        self.ctx = make_test_context()

    def test_advance_after_three_consecutive(self) -> None:
        lesson_id = "home_row"
        ts = int(time.time())

        # Two good sessions isn't enough
        for i in range(2):
            self.ctx.storage.insert_session(SessionRecord(
                ts_unix=ts + i,
                prompt_len=10, typed_len=10, elapsed_ms=5000,
                wpm=20.0, accuracy=95.0, errors=0,
                lesson_id=lesson_id
            ))
        self.assertFalse(should_advance(self.ctx.storage, lesson_id, 3, 95.0, 0.0))

        # Third good session => advance
        self.ctx.storage.insert_session(SessionRecord(
            ts_unix=ts + 2,
            prompt_len=10, typed_len=10, elapsed_ms=5000,
            wpm=20.0, accuracy=95.0, errors=0,
            lesson_id=lesson_id
        ))
        self.assertTrue(should_advance(self.ctx.storage, lesson_id, 3, 95.0, 0.0))

    def test_breaks_streak_if_one_is_bad(self) -> None:
        lesson_id = "top_row"
        ts = int(time.time())

        self.ctx.storage.insert_session(SessionRecord(ts+0, 10, 10, 5000, 20.0, 96.0, 0, lesson_id))
        self.ctx.storage.insert_session(SessionRecord(ts+1, 10, 10, 5000, 20.0, 94.9, 1, lesson_id))  # below 95
        self.ctx.storage.insert_session(SessionRecord(ts+2, 10, 10, 5000, 20.0, 96.0, 0, lesson_id))

        self.assertFalse(should_advance(self.ctx.storage, lesson_id, 3, 95.0, 0.0))

    def test_optional_wpm_gate(self) -> None:
        lesson_id = "bottom_row"
        ts = int(time.time())

        for i in range(3):
            self.ctx.storage.insert_session(SessionRecord(ts+i, 10, 10, 5000, 19.0, 96.0, 0, lesson_id))

        # Needs >= 20 WPM; should fail
        self.assertFalse(should_advance(self.ctx.storage, lesson_id, 3, 95.0, 20.0))
