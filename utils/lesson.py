"""
Metadata:
  File: utils/lesson.py
  Purpose: Lesson plans with allowed character sets + warmups + progression order
  Notes:
    - Lessons gate which characters can appear in adaptive prompts/drills.
    - LESSON_ORDER defines the default progression sequence.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional
import random
import string


def _set_str(s: str) -> str:
    """Return a stable unique set as a sorted string."""
    return "".join(sorted(set(s)))


@dataclass(frozen=True)
class LessonPlan:
    lesson_id: str
    title: str
    allowed: str  # stable unique set as a string

    def is_allowed(self, ch: str) -> bool:
        return ch in self.allowed

    def is_allowed_text(self, text: str) -> bool:
        # allow newlines for prompt formatting
        return all((c in self.allowed) or (c == "\n") for c in text)

    def warmup_drill(self) -> str:
        """
        Generate a structured warm-up using a subset of allowed characters.
        """
        subset = "".join(sorted(set(self.allowed)))
        pick = subset[:30] if len(subset) > 30 else subset
        if not pick:
            pick = "asdfjkl;"
        blocks = []
        for _ in range(6):
            blocks.append("".join(random.choice(pick) for _ in range(18)))
        return " ".join(blocks)

    def synthetic_sentence(self, max_chars: int) -> str:
        """
        Generate a synthetic "sentence" constrained to allowed characters.
        Useful when the corpus cannot satisfy strict lesson gates.
        """
        pick = "".join(sorted(set(self.allowed)))
        if not pick:
            pick = "asdfjkl;"
        words = []
        while len(" ".join(words)) < max_chars:
            wlen = random.randint(3, 8)
            words.append("".join(random.choice(pick) for _ in range(wlen)))
        return " ".join(words)[:max_chars]


# --- Character sets ---
LOWER = string.ascii_lowercase
UPPER = string.ascii_uppercase
DIGITS = string.digits
SPACE = " "

# Symbols / punctuation (includes backslash). Keep printable, common characters.
PUNCT = ",.;:'\"!?()-_/\\"
BRACKETS = "[]{}"
MATH = "+=*<>"
EXTRA = "@#$%^&|~`"

HOME = "asdfghjkl;"
TOP = "qwertyuiop[]\\"
BOTTOM = "zxcvbnm,./"
SYMBOLS = PUNCT + BRACKETS + MATH + EXTRA

# --- Lesson definitions ---
LESSONS: Dict[str, LessonPlan] = {
    "home_row": LessonPlan(
        lesson_id="home_row",
        title="Home row (lowercase)",
        allowed=_set_str(HOME + SPACE),
    ),
    "top_row": LessonPlan(
        lesson_id="top_row",
        title="Top row (lowercase)",
        allowed=_set_str(TOP + HOME + SPACE),
    ),
    "bottom_row": LessonPlan(
        lesson_id="bottom_row",
        title="Bottom row (lowercase)",
        allowed=_set_str(BOTTOM + HOME + SPACE),
    ),
    "numbers": LessonPlan(
        lesson_id="numbers",
        title="Numbers (0-9) + basics",
        allowed=_set_str(DIGITS + HOME + SPACE),
    ),
    "symbols": LessonPlan(
        lesson_id="symbols",
        title="Punctuation & symbols",
        allowed=_set_str(SYMBOLS + DIGITS + HOME + TOP + BOTTOM + SPACE),
    ),
    "mixed": LessonPlan(
        lesson_id="mixed",
        title="Mixed (letters + numbers + punctuation)",
        allowed=_set_str(LOWER + UPPER + DIGITS + SYMBOLS + SPACE),
    ),
}

# --- Progression order ---
LESSON_ORDER: List[str] = ["home_row", "top_row", "bottom_row", "numbers", "symbols", "mixed"]


def next_lesson_id(current: str) -> Optional[str]:
    """
    Return the next lesson id in LESSON_ORDER.
    If current is unknown, fall back to 'mixed'.
    If at end, return None.
    """
    if current not in LESSON_ORDER:
        return "mixed"
    idx = LESSON_ORDER.index(current)
    if idx >= len(LESSON_ORDER) - 1:
        return None
    return LESSON_ORDER[idx + 1]
