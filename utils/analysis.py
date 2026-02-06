"""
Metadata:
  File: utils/analysis.py
  Purpose: Typing analysis utilities (live metrics + stat deltas).
  Design goals:
    - Resilient to Tkinter interleaving (never IndexError on length mismatch)
    - Backwards compatible with older UI call signatures
    - Stdlib-only
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional
import logging
import time


@dataclass(frozen=True)
class LiveMetrics:
    prompt_len: int
    typed_len: int
    elapsed_ms: int
    wpm: float
    accuracy: float
    errors: int
    correct: int


@dataclass(frozen=True)
class CharStat:
    """
    Per-character delta used for DB upsert.
    Must match Storage.upsert_char_stats expectations.
    """
    ch: str
    attempts: int
    errors: int
    total_latency_ms: int


class Analyzer:
    """
    Analyzer: canonical implementation.

    Preferred signature:
      compute_live(prompt_text, typed_text, error_mask, start_ts_unix, latency_ms?, now_ts_unix?)
    """

    def __init__(self, wpm_word_len: int = 5, logger: Optional[logging.Logger] = None, diagnostics: bool = False) -> None:
        self._wpm_word_len = max(1, int(wpm_word_len))
        self._logger = logger
        self._diagnostics = diagnostics

    def compute_live(
        self,
        prompt_text: str,
        typed_text: str,
        error_mask: List[bool],
        start_ts_unix: float,
        latency_ms: Optional[List[int]] = None,
        now_ts_unix: Optional[float] = None,
    ) -> LiveMetrics:
        now = time.time() if now_ts_unix is None else now_ts_unix
        elapsed_ms = max(0, int((now - start_ts_unix) * 1000))

        prompt_len = len(prompt_text)
        typed_len = len(typed_text)
        comp_len = min(prompt_len, typed_len)

        mask_len = len(error_mask)
        correct = 0
        errors = 0

        for i in range(comp_len):
            is_err = error_mask[i] if i < mask_len else (typed_text[i] != prompt_text[i])
            if is_err:
                errors += 1
            else:
                correct += 1

        # Typed beyond prompt counts as errors
        if typed_len > prompt_len:
            errors += (typed_len - prompt_len)

        # Accuracy uses typed length as denominator (common UX expectation)
        denom = max(1, typed_len)
        accuracy = (correct / denom) * 100.0

        minutes = max(1e-9, elapsed_ms / 60000.0)
        wpm = (typed_len / float(self._wpm_word_len)) / minutes

        if self._diagnostics and self._logger:
            self._logger.debug(
                "compute_live: prompt_len=%d typed_len=%d comp_len=%d mask_len=%d errors=%d correct=%d",
                prompt_len, typed_len, comp_len, mask_len, errors, correct
            )

        return LiveMetrics(
            prompt_len=prompt_len,
            typed_len=typed_len,
            elapsed_ms=elapsed_ms,
            wpm=float(wpm),
            accuracy=float(accuracy),
            errors=int(errors),
            correct=int(correct),
        )

    def build_char_deltas(
        self,
        prompt: str,
        typed: str,
        per_index_latency_ms: List[int],
        error_mask: List[bool],
    ) -> List[CharStat]:
        """
        Build per-character deltas attributed to the EXPECTED prompt characters.
        (i.e., prompt[i] gets the attempt/error/latency at that position)
        """
        comp_len = min(len(prompt), len(typed))
        lat_len = len(per_index_latency_ms)
        mask_len = len(error_mask)

        agg: dict[str, tuple[int, int, int]] = {}  # ch -> (attempts, errors, total_latency_ms)

        for i in range(comp_len):
            ch = prompt[i]
            if ch in ("\n", "\r", "\t"):
                continue
            attempts, errs, lat = agg.get(ch, (0, 0, 0))
            attempts += 1
            if i < mask_len and error_mask[i]:
                errs += 1
            if i < lat_len:
                lat += max(0, int(per_index_latency_ms[i]))
            agg[ch] = (attempts, errs, lat)

        return [CharStat(ch=k, attempts=a, errors=e, total_latency_ms=l) for k, (a, e, l) in agg.items()]


class TypingAnalyzer:
    """
    Backwards-compatible façade for UI modules that call:
      compute_live(prompt=..., typed=..., start_ms=..., error_mask=...)
    and
      build_char_deltas(prompt=..., typed=..., per_index_latency_ms=..., error_mask=...)
    """

    def __init__(self, wpm_word_len: int = 5, logger: Optional[logging.Logger] = None, diagnostics: bool = False) -> None:
        self._impl = Analyzer(wpm_word_len=wpm_word_len, logger=logger, diagnostics=diagnostics)

    def compute_live(self, **kwargs) -> LiveMetrics:
        """
        Supports both keyword styles.

        UI style:
          compute_live(prompt=str, typed=str, start_ms=int, error_mask=list[bool])

        Canonical style:
          compute_live(prompt_text=str, typed_text=str, start_ts_unix=float, error_mask=list[bool], latency_ms=?)
        """
        # UI style
        if "prompt" in kwargs or "typed" in kwargs or "start_ms" in kwargs:
            prompt = str(kwargs.get("prompt", ""))
            typed = str(kwargs.get("typed", ""))
            start_ms = int(kwargs.get("start_ms", int(time.time() * 1000)))
            start_ts_unix = start_ms / 1000.0
            error_mask = kwargs.get("error_mask", [])
            if not isinstance(error_mask, list):
                error_mask = list(error_mask)
            latency_ms = kwargs.get("per_index_latency_ms") or kwargs.get("latency_ms")

            return self._impl.compute_live(
                prompt_text=prompt,
                typed_text=typed,
                error_mask=error_mask,
                start_ts_unix=start_ts_unix,
                latency_ms=latency_ms if isinstance(latency_ms, list) else None,
            )

        # Canonical style
        prompt_text = str(kwargs.get("prompt_text", ""))
        typed_text = str(kwargs.get("typed_text", ""))
        start_ts_unix = float(kwargs.get("start_ts_unix", time.time()))
        error_mask = kwargs.get("error_mask", [])
        if not isinstance(error_mask, list):
            error_mask = list(error_mask)
        latency_ms = kwargs.get("latency_ms")

        return self._impl.compute_live(
            prompt_text=prompt_text,
            typed_text=typed_text,
            error_mask=error_mask,
            start_ts_unix=start_ts_unix,
            latency_ms=latency_ms if isinstance(latency_ms, list) else None,
        )

    def build_char_deltas(
        self,
        prompt: str,
        typed: str,
        per_index_latency_ms: List[int],
        error_mask: List[bool],
    ) -> List[CharStat]:
        return self._impl.build_char_deltas(
            prompt=prompt,
            typed=typed,
            per_index_latency_ms=per_index_latency_ms,
            error_mask=error_mask,
        )
