"""
Metadata:
  File: utils/practice.py
  Purpose: Adaptive practice prompt generation (weakness-aware + lesson-aware)
  Enhancements:
    - Uses weak chars + weak bigrams/trigrams
    - Lesson plans gate allowed character sets
    - Micro-drills (chars, n-grams, numbers, punctuation) WITHOUT labels
    - Per-lesson drill intensity scaling
    - Difficulty markers per line: [E] [M] [H] (UI colors/segments by difficulty)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Iterable
import logging
import random
import string

from utils.config import AppConfig
from utils.storage import Storage
from utils.lesson import LessonPlan, LESSONS
from utils.ngram import score_char_stat, score_ngram_stat


# Lightweight corpus of general practice sentences (filtered by lesson gate)
_CORPUS: list[str] = [
    "The quick brown fox jumps over the lazy dog.",
    "Typing is a skill: slow is smooth, smooth is fast.",
    "Focus on accuracy first, then let speed arrive naturally.",
    "Keep your wrists neutral and use a light touch on the keys.",
    "Short practice sessions daily beat long sessions occasionally.",
    "Measure progress by consistency, not just peak speed.",
    "Breathe, relax your shoulders, and keep your eyes on the screen.",
    "Aim for rhythm. Small improvements compound over time.",
    "A calm pace reduces errors and builds reliable muscle memory.",
    "Precision today becomes speed tomorrow.",
    "Numbers: 12345 67890, punctuation: ,.;:'\"!?()[]{}-_/\\",
]

# IMPORTANT: do NOT use raw string here; escaping is intentional and safe.
_PUNCT_SET = set(",.;:'\"!?()-_/\\") | set("[]{}") | set("+=*<>") | set("@#$%^&|~`")
_DIGIT_SET = set(string.digits)

# Intensity scaling by lesson_id (fallback handled)
# Higher intensity = more reps + longer mixes + more emphasis on weak ngrams.
_INTENSITY_BY_LESSON: dict[str, float] = {
    "home_row": 0.8,
    "top_row": 1.0,
    "bottom_row": 1.0,
    "numbers": 1.1,
    "punctuation": 1.15,
    "symbols": 1.2,
    "mixed": 1.0,
}


@dataclass(frozen=True)
class PromptPlan:
    prompt: str
    weak_chars: list[str]
    weak_ngrams: list[str]
    lesson_id: str


class PracticeEngine:
    def __init__(self, config: AppConfig, storage: Storage, logger: logging.Logger) -> None:
        self._cfg = config
        self._storage = storage
        self._logger = logger
        random.seed()

    def get_lesson(self, lesson_id: str) -> LessonPlan:
        return LESSONS.get(lesson_id, LESSONS["mixed"])

    def _intensity(self, lesson_id: str) -> float:
        base = float(_INTENSITY_BY_LESSON.get(lesson_id, 1.0))
        # If your AppConfig ever adds an overall multiplier, respect it (safe/default = 1.0)
        mult = float(getattr(getattr(self._cfg, "adaptive", object()), "intensity_multiplier", 1.0))
        return max(0.5, min(2.0, base * mult))

    def get_weak_chars(self, lesson_id: str) -> list[str]:
        lesson = self.get_lesson(lesson_id)
        stats = self._storage.get_char_stats()
        ranked = sorted(stats, key=score_char_stat, reverse=True)

        weak: list[str] = []
        for cs in ranked:
            if cs.attempts < 6:
                continue
            ch = cs.ch
            if ch in ("\n", "\r", "\t"):
                continue
            if not lesson.is_allowed(ch):
                continue
            weak.append(ch)
            if len(weak) >= int(self._cfg.adaptive.weak_char_count):
                break
        return weak

    def get_weak_ngrams(self, lesson_id: str) -> list[str]:
        lesson = self.get_lesson(lesson_id)
        grams = self._storage.get_ngram_stats()
        ranked = sorted(grams, key=score_ngram_stat, reverse=True)

        out: list[str] = []
        for ng in ranked:
            if ng.attempts < 4:
                continue
            if not lesson.is_allowed_text(ng.gram):
                continue
            out.append(ng.gram)
            if len(out) >= 10:
                break
        return out

    def _filter_allowed(self, lesson: LessonPlan, chars: Iterable[str]) -> list[str]:
        return [c for c in chars if lesson.is_allowed(c) and c not in ("\n", "\r", "\t")]

    def _build_char_drill_lines(self, weak_chars: list[str], lesson: LessonPlan, intensity: float) -> list[str]:
        """
        Returns lines WITHOUT labels, but suitable for difficulty tagging.
        """
        if not weak_chars:
            warm = lesson.warmup_drill()
            return [warm] if warm else []

        reps_base = int(self._cfg.adaptive.drill_repeat)
        reps = max(6, int(reps_base * intensity))

        # Easy: grouped triples of each weak char
        easy_parts: list[str] = []
        for ch in weak_chars[:6]:
            easy_parts.append(((ch * 3) + " ") * max(1, reps // 10))
        easy_line = " ".join(easy_parts).strip()

        # Medium: alternating weak chars (short rhythm)
        med_len = min(120, max(48, int(60 * intensity)))
        med_line = "".join(random.choice(weak_chars[: min(10, len(weak_chars))]) for _ in range(med_len))

        # Hard: longer blend
        hard_len = min(220, max(90, int(140 * intensity)))
        hard_line = "".join(random.choice(weak_chars) for _ in range(hard_len))

        out: list[str] = []
        if easy_line:
            out.append(easy_line)
        if med_line:
            out.append(med_line)
        if hard_line:
            out.append(hard_line)
        return out

    def _build_ngram_drill_lines(self, weak_ngrams: list[str], lesson: LessonPlan, intensity: float) -> list[str]:
        if not weak_ngrams:
            return []

        grams = [g for g in weak_ngrams if lesson.is_allowed_text(g)]
        if not grams:
            return []

        reps = max(4, int(6 * intensity))

        # Easy: repeated single grams
        easy = " ".join((g + " ") * reps for g in grams[:6]).strip()

        # Medium: interleave grams
        med = " ".join(random.choice(grams) for _ in range(max(12, int(14 * intensity))))

        # Hard: compact run with less spacing
        hard = "".join((random.choice(grams) + " ") for _ in range(max(16, int(22 * intensity)))).strip()

        return [easy, med, hard]

    def _pick_sentences(self, lesson: LessonPlan, weak_chars: list[str], weak_ngrams: list[str], max_chars: int) -> str:
        def fits_lesson(s: str) -> bool:
            return lesson.is_allowed_text(s)

        candidates = [s for s in _CORPUS if fits_lesson(s)]
        if not candidates:
            return lesson.synthetic_sentence(max_chars=max_chars)

        preferred: list[str] = []
        for s in candidates:
            if weak_ngrams and any(g in s for g in weak_ngrams[:6]):
                preferred.append(s)
            elif weak_chars and any(c in s for c in weak_chars[:6]):
                preferred.append(s)

        pool = preferred if preferred else candidates
        random.shuffle(pool)

        out: list[str] = []
        total = 0
        for s in pool:
            if total + len(s) + 1 > max_chars:
                continue
            out.append(s)
            total += len(s) + 1
            if len(out) >= 4:
                break

        joined = " ".join(out).strip()
        return (joined if joined else lesson.synthetic_sentence(max_chars=max_chars))[:max_chars]

    def _mark_lines(self, easy: list[str], med: list[str], hard: list[str]) -> list[str]:
        out: list[str] = []
        out += [f"[E] {s}" for s in easy if s.strip()]
        out += [f"[M] {s}" for s in med if s.strip()]
        out += [f"[H] {s}" for s in hard if s.strip()]
        return out

    # ---------- Public prompt generation ----------
    def next_prompt(self, lesson_id: str, custom_text: Optional[str] = None) -> PromptPlan:
        lesson = self.get_lesson(lesson_id)
        max_chars = int(self._cfg.adaptive.max_prompt_chars)
        intensity = self._intensity(lesson_id)

        if custom_text and custom_text.strip():
            prompt = custom_text.strip().replace("\r\n", "\n")
            if len(prompt) > max_chars:
                prompt = prompt[:max_chars]
            return PromptPlan(
                prompt=prompt,
                weak_chars=self.get_weak_chars(lesson_id),
                weak_ngrams=self.get_weak_ngrams(lesson_id),
                lesson_id=lesson_id,
            )

        weak_chars = self.get_weak_chars(lesson_id)
        weak_ngrams = self.get_weak_ngrams(lesson_id)

        # Build drill blocks (no labels; difficulty marked by [E]/[M]/[H])
        char_lines = self._build_char_drill_lines(weak_chars, lesson, intensity)
        ng_lines = self._build_ngram_drill_lines(weak_ngrams, lesson, intensity)

        # Segment: E/M/H
        easy_lines = char_lines[:1] + ng_lines[:1]
        med_lines = char_lines[1:2] + ng_lines[1:2]
        hard_lines = char_lines[2:3] + ng_lines[2:3]

        drill_lines = self._mark_lines(easy_lines, med_lines, hard_lines)

        # Budgeting: drills vs real sentences
        drill_budget = int(max_chars * float(self._cfg.adaptive.mix_drill_ratio))
        drill_block = "\n".join(drill_lines).strip()
        drill_block = drill_block[:drill_budget].rstrip()

        remaining = max_chars - len(drill_block) - (2 if drill_block else 0)
        real = self._pick_sentences(lesson, weak_chars, weak_ngrams, max_chars=max(0, remaining))

        # Put real content as medium difficulty by default (readability)
        real_block = f"[M] {real}".strip()

        prompt = (drill_block + ("\n\n" if drill_block else "") + real_block).strip()
        if len(prompt) > max_chars:
            prompt = prompt[:max_chars].rstrip()

        self._logger.info(
            "Generated prompt lesson=%s len=%d weak_chars=%s weak_ngrams=%s",
            lesson_id, len(prompt), "".join(weak_chars[:12]), ",".join(weak_ngrams[:6])
        )

        return PromptPlan(prompt=prompt, weak_chars=weak_chars, weak_ngrams=weak_ngrams, lesson_id=lesson_id)

    # ---------- Micro-drills (for UI buttons) ----------
    def micro_drill_weak_chars(self, lesson_id: str, max_chars: int = 240) -> str:
        lesson = self.get_lesson(lesson_id)
        intensity = self._intensity(lesson_id)

        weak = self.get_weak_chars(lesson_id)[:10]
        weak = self._filter_allowed(lesson, weak)

        lines = self._build_char_drill_lines(weak, lesson, intensity)
        # Tag difficulty to allow UI coloring; NO labels like "DRILL:"
        easy = lines[:1]
        med = lines[1:2]
        hard = lines[2:3]
        out = "\n".join(self._mark_lines(easy, med, hard)).strip()
        return out[:max_chars].strip()

    def micro_drill_weak_ngrams(self, lesson_id: str, max_chars: int = 240) -> str:
        lesson = self.get_lesson(lesson_id)
        intensity = self._intensity(lesson_id)

        weak_ng = self.get_weak_ngrams(lesson_id)[:10]
        if not weak_ng:
            return self.micro_drill_weak_chars(lesson_id, max_chars=max_chars)

        lines = self._build_ngram_drill_lines(weak_ng, lesson, intensity)
        easy = lines[:1]
        med = lines[1:2]
        hard = lines[2:3]
        out = "\n".join(self._mark_lines(easy, med, hard)).strip()
        return out[:max_chars].strip()

    def micro_drill_numbers(self, lesson_id: str, max_chars: int = 240) -> str:
        lesson = self.get_lesson(lesson_id)
        intensity = self._intensity(lesson_id)

        digits = [d for d in _DIGIT_SET if lesson.is_allowed(d)]
        if not digits:
            return self.micro_drill_weak_chars(lesson_id, max_chars=max_chars)

        # Easy: spaced 3-digit groups
        easy = " ".join("".join(random.choice(digits) for _ in range(3)) for _ in range(max(8, int(8 * intensity))))
        # Medium: longer groups
        med = " ".join("".join(random.choice(digits) for _ in range(5)) for _ in range(max(6, int(7 * intensity))))
        # Hard: contiguous run
        hard = "".join(random.choice(digits) for _ in range(max(40, int(60 * intensity))))

        out = "\n".join(self._mark_lines([easy], [med], [hard])).strip()
        return out[:max_chars].strip()

    def micro_drill_punctuation(self, lesson_id: str, max_chars: int = 240) -> str:
        lesson = self.get_lesson(lesson_id)
        intensity = self._intensity(lesson_id)

        punct = [p for p in _PUNCT_SET if lesson.is_allowed(p)]
        if not punct:
            return self.micro_drill_weak_chars(lesson_id, max_chars=max_chars)

        easy = " ".join("".join(random.choice(punct) for _ in range(2)) for _ in range(max(16, int(16 * intensity))))
        med = " ".join("".join(random.choice(punct) for _ in range(4)) for _ in range(max(10, int(10 * intensity))))
        hard = "".join(random.choice(punct) for _ in range(max(40, int(60 * intensity))))

        out = "\n".join(self._mark_lines([easy], [med], [hard])).strip()
        return out[:max_chars].strip()
