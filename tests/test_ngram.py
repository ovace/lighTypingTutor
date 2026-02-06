from __future__ import annotations

import unittest
from utils.ngram import build_ngram_deltas


class TestNgram(unittest.TestCase):
    def test_build_ngram_deltas_counts(self) -> None:
        prompt = "testing"
        typed = "testing"
        per_lat = [10] * len(typed)
        err = [False] * len(typed)

        deltas = build_ngram_deltas(prompt, typed, per_lat, err)

        # Check we have both bigrams and trigrams
        grams = {(d.gram, d.n) for d in deltas}
        self.assertIn(("te", 2), grams)
        self.assertIn(("tes", 3), grams)

        # Spot-check attempts
        te = [d for d in deltas if d.gram == "te" and d.n == 2][0]
        self.assertEqual(te.attempts, 1)
        self.assertEqual(te.errors, 0)
        self.assertEqual(te.total_latency_ms, 20)  # 10 + 10

    def test_ngram_errors_if_any_char_wrong(self) -> None:
        prompt = "test"
        typed = "tEst"  # mismatch at index 1
        per_lat = [5, 5, 5, 5]
        err = [False, True, False, False]

        deltas = build_ngram_deltas(prompt, typed, per_lat, err)
        # "te" spans [0,1] -> should be error
        te = [d for d in deltas if d.gram == "te" and d.n == 2][0]
        self.assertEqual(te.errors, 1)

    def test_skips_newline_windows(self) -> None:
        prompt = "ab\ncd"
        typed = "ab\ncd"
        per_lat = [3] * len(typed)
        err = [False] * len(typed)

        deltas = build_ngram_deltas(prompt, typed, per_lat, err)
        grams = [d.gram for d in deltas]
        # Any gram containing '\n' should be skipped; so "b\n" must not exist
        self.assertNotIn("b\n", grams)
        self.assertNotIn("ab\n", grams)
