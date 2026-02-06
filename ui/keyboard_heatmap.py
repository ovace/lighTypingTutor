"""
Metadata:
  File: ui/keyboard_heatmap.py
  Purpose: Lightweight keyboard heatmap (Canvas-based)
  Modes:
    - combined: error rate + latency
    - accuracy: error rate only
    - latency: latency only
    - shift: shift strain / shift-miss signals
"""

from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from typing import Dict, Optional, List, Literal

from utils.storage import CharStat


HeatmapMode = Literal["combined", "accuracy", "latency", "shift"]

# Layout: show ShiftL/ShiftR separately for strain visualization.
_ROWS = [
    ["`", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=", "Back"],
    ["Tab", "q", "w", "e", "r", "t", "y", "u", "i", "o", "p", "[", "]", "\\"],
    ["Caps", "a", "s", "d", "f", "g", "h", "j", "k", "l", ";", "'", "Enter"],
    ["ShiftL", "z", "x", "c", "v", "b", "n", "m", ",", ".", "/", "ShiftR"],
    ["Space"]
]

_SPECIAL_TO_CHAR = {"Space": " ", ";": ";", "'": "'", ",": ",", ".": ".", "/": "/", "\\": "\\"}

# Shift-needed for these printable outputs:
_SHIFTED_SYMBOLS = set("~!@#$%^&*()_+{}|:\"<>?")
# Map shifted symbols back to their base keys for heatmap aggregation.
_SHIFT_TO_BASE = {
    "~": "`",
    "!": "1",
    "@": "2",
    "#": "3",
    "$": "4",
    "%": "5",
    "^": "6",
    "&": "7",
    "*": "8",
    "(": "9",
    ")": "0",
    "_": "-",
    "+": "=",
    "{": "[",
    "}": "]",
    "|": "\\",
    ":": ";",
    "\"": "'",
    "<": ",",
    ">": ".",
    "?": "/",
}
# For recommended side, we use a simple “left-hand key” heuristic.
_LEFT_SIDE = set("`12345qwertasdfgzxcvb")  # rough
_RIGHT_SIDE = set("67890-=yuiophjklnm[]\\;',./")  # rough


@dataclass
class _KeyRect:
    x1: int
    y1: int
    x2: int
    y2: int
    label: str
    rect_id: int
    text_id: int


class KeyboardHeatmap:
    def __init__(self, parent: tk.Widget) -> None:
        self._parent = parent
        self._canvas = tk.Canvas(parent, width=440, height=260, highlightthickness=0)
        self._keys: list[_KeyRect] = []

        self._mode: HeatmapMode = "combined"

        # Long-term stats aggregated (per character)
        self._lt_attempts: Dict[str, int] = {}
        self._lt_errors: Dict[str, int] = {}
        self._lt_lat: Dict[str, int] = {}

        # Session overlay (per expected character)
        self._s_attempts: Dict[str, int] = {}
        self._s_errors: Dict[str, int] = {}
        self._s_lat: Dict[str, int] = {}

        # Shift overlay (session-only; good enough for “strain” feel)
        self._shift_required: int = 0
        self._shift_missing: int = 0
        self._shift_left_load: int = 0   # recommended right/left shift usage by expected key side
        self._shift_right_load: int = 0

    def mount(self) -> None:
        self._canvas.pack(fill=tk.Y, expand=False)
        self._draw_keyboard()

    def set_mode(self, mode: HeatmapMode) -> None:
        self._mode = mode
        self._render_intensity()

    def update_from_stats(self, stats: List[CharStat]) -> None:
        self._lt_attempts.clear()
        self._lt_errors.clear()
        self._lt_lat.clear()

        for cs in stats:
            ch = self.normalize_key(cs.ch)
            if ch is None:
                continue
            self._lt_attempts[ch] = self._lt_attempts.get(ch, 0) + cs.attempts
            self._lt_errors[ch] = self._lt_errors.get(ch, 0) + cs.errors
            self._lt_lat[ch] = self._lt_lat.get(ch, 0) + cs.total_latency_ms

        self._render_intensity()

    def update_session_overlay(
        self,
        attempts: Dict[str, int],
        errors: Dict[str, int],
        lat_ms: Dict[str, int],
        shift_required: int,
        shift_missing: int,
        shift_left_load: int,
        shift_right_load: int,
    ) -> None:
        def norm_map(src: Dict[str, int]) -> Dict[str, int]:
            out: Dict[str, int] = {}
            for k, v in src.items():
                nk = self.normalize_key(k)
                if nk is None:
                    continue
                out[nk] = out.get(nk, 0) + int(v)
            return out

        self._s_attempts = norm_map(attempts)
        self._s_errors = norm_map(errors)
        self._s_lat = norm_map(lat_ms)

        self._shift_required = int(shift_required)
        self._shift_missing = int(shift_missing)
        self._shift_left_load = int(shift_left_load)
        self._shift_right_load = int(shift_right_load)

        self._render_intensity()

    # ---------- drawing ----------
    def _draw_keyboard(self) -> None:
        self._canvas.delete("all")
        self._keys.clear()

        key_w = 26
        key_h = 30
        gap = 4

        x0 = 8
        y = 8

        for row in _ROWS:
            x = x0
            for label in row:
                w = key_w
                if label in ("Back", "Tab", "Caps", "Enter"):
                    w = int(key_w * 1.7)
                if label in ("ShiftL", "ShiftR"):
                    w = int(key_w * 2.0)
                if label == "Space":
                    w = int(key_w * 8.2)

                rect = self._canvas.create_rectangle(x, y, x + w, y + key_h, outline="#888", fill="#f2f2f2")
                text = self._canvas.create_text(x + w / 2, y + key_h / 2, text=label, font=("Segoe UI", 9))
                self._keys.append(_KeyRect(x, y, x + w, y + key_h, label, rect, text))

                x += w + gap
            y += key_h + gap

        self._render_intensity()

    def _key_label_to_char(self, label: str) -> Optional[str]:
        if label in ("ShiftL", "ShiftR", "Tab", "Caps", "Enter", "Back"):
            return None
        if label in _SPECIAL_TO_CHAR:
            return _SPECIAL_TO_CHAR[label]
        if len(label) == 1:
            return label
        return None

    @staticmethod
    def normalize_key(ch: str) -> Optional[str]:
        if ch in ("\n", "\r", "\t"):
            return None
        if ch.isalpha() and ch.upper() == ch and ch.lower() != ch:
            ch = ch.lower()
        ch = _SHIFT_TO_BASE.get(ch, ch)
        return ch

    @staticmethod
    def requires_shift(expected_char: str) -> bool:
        if expected_char.isalpha() and expected_char.upper() == expected_char and expected_char.lower() != expected_char:
            return True
        if expected_char in _SHIFTED_SYMBOLS:
            return True
        return False

    @staticmethod
    def recommended_shift_side(expected_char: str) -> Optional[str]:
        """
        Returns 'L' or 'R' for which Shift is typically recommended based on which side the key is on.
        If expected char is uppercase, we inspect its lowercase.
        """
        ch = expected_char
        if ch.isalpha():
            ch = ch.lower()
        if ch in _LEFT_SIDE:
            return "R"  # left-hand key -> use right shift
        if ch in _RIGHT_SIDE:
            return "L"  # right-hand key -> use left shift
        return None

    def _intensity_score(self, ch: str) -> float:
        a = self._lt_attempts.get(ch, 0) + self._s_attempts.get(ch, 0)
        e = self._lt_errors.get(ch, 0) + self._s_errors.get(ch, 0)
        lat = self._lt_lat.get(ch, 0) + self._s_lat.get(ch, 0)

        if a <= 0:
            return 0.0

        err_rate = e / max(1, a)
        avg_lat_s = (lat / max(1, a)) / 1000.0

        if self._mode == "accuracy":
            return err_rate
        if self._mode == "latency":
            return min(1.0, avg_lat_s * 0.35)  # ~3s => 1.0
        # combined
        return (err_rate * 1.0) + min(0.6, avg_lat_s * 0.20)

    def _score_to_fill(self, score: float) -> str:
        s = max(0.0, min(1.0, score * 1.4))
        v = int(242 - (242 - 90) * s)
        return f"#{v:02x}{v:02x}{v:02x}"

    def _render_intensity(self) -> None:
        # Normal keys
        for k in self._keys:
            if k.label == "ShiftL":
                self._render_shift_key(k, side="L")
                continue
            if k.label == "ShiftR":
                self._render_shift_key(k, side="R")
                continue

            ch = self._key_label_to_char(k.label)
            if ch is None:
                self._canvas.itemconfigure(k.rect_id, fill="#e8e8e8")
                continue

            if self._mode == "shift":
                # In shift mode, de-emphasize normal keys slightly
                self._canvas.itemconfigure(k.rect_id, fill="#efefef")
                continue

            score = self._intensity_score(ch)
            self._canvas.itemconfigure(k.rect_id, fill=self._score_to_fill(score))

        # Legend
        self._canvas.delete("legend")
        if self._mode == "accuracy":
            msg = "Mode: Accuracy (darker = more errors)"
        elif self._mode == "latency":
            msg = "Mode: Latency (darker = slower keys)"
        elif self._mode == "shift":
            msg = "Mode: Shift (darker Shift = more strain / misses)"
        else:
            msg = "Mode: Combined (errors + latency)"
        self._canvas.create_text(220, 244, text=msg, tags="legend", font=("Segoe UI", 9))

    def _render_shift_key(self, k: _KeyRect, side: str) -> None:
        if self._mode != "shift":
            self._canvas.itemconfigure(k.rect_id, fill="#f2f2f2")
            return

        # “Strain” is based on recommended load; “miss” adds penalty.
        load = self._shift_left_load if side == "L" else self._shift_right_load
        miss_penalty = self._shift_missing / max(1, self._shift_required) if self._shift_required else 0.0

        # Normalize load with a soft cap
        load_score = min(1.0, load / 40.0)
        score = (load_score * 0.8) + (miss_penalty * 0.6)

        self._canvas.itemconfigure(k.rect_id, fill=self._score_to_fill(score))
