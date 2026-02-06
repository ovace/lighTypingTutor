"""
Metadata:
  File: utils/ngram.py
  Purpose: Bigram/Trigram deltas + scoring functions
  Approach:
    - An n-gram attempt occurs when the prompt has that n-gram at position i
    - It's an error if any character within the n-gram is wrong (typed mismatch)
    - Latency is attributed as sum of per-index latencies across the n-gram window
"""

from __future__ import annotations

from typing import Dict, List
from utils.storage import NgramStat, CharStat


def score_char_stat(cs: CharStat) -> float:
    if cs.attempts <= 0:
        return 0.0
    err_rate = cs.errors / cs.attempts
    avg_lat = (cs.total_latency_ms / max(1, cs.attempts)) / 1000.0
    return (err_rate * 10.0) + (avg_lat * 1.5)


def score_ngram_stat(ns: NgramStat) -> float:
    if ns.attempts <= 0:
        return 0.0
    err_rate = ns.errors / ns.attempts
    avg_lat = (ns.total_latency_ms / max(1, ns.attempts)) / 1000.0
    # n-grams tend to be rarer; keep scoring strong on errors
    return (err_rate * 12.0) + (avg_lat * 1.2) + (0.2 if ns.n == 3 else 0.0)


def build_ngram_deltas(
    prompt: str,
    typed: str,
    per_index_latency_ms: List[int],
    error_mask: List[bool],
) -> List[NgramStat]:
    """
    Build deltas for bigrams and trigrams across the overlapped typed region.
    """
    n = min(len(prompt), len(typed))
    deltas: Dict[str, NgramStat] = {}

    for size in (2, 3):
        for i in range(0, n - size + 1):
            gram = prompt[i : i + size]

            # skip grams with newlines/tabs
            if any(c in ("\n", "\r", "\t") for c in gram):
                continue

            attempts = 1
            gram_error = 1 if any(error_mask[i + j] for j in range(size)) else 0
            lat = 0
            for j in range(size):
                idx = i + j
                if 0 <= idx < len(per_index_latency_ms):
                    lat += max(0, per_index_latency_ms[idx])

            prev = deltas.get(gram)
            if prev is None:
                deltas[gram] = NgramStat(gram=gram, n=size, attempts=attempts, errors=gram_error, total_latency_ms=lat)
            else:
                deltas[gram] = NgramStat(
                    gram=gram,
                    n=size,
                    attempts=prev.attempts + attempts,
                    errors=prev.errors + gram_error,
                    total_latency_ms=prev.total_latency_ms + lat,
                )

    return list(deltas.values())
