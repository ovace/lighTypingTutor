"""
Metadata:
  File: ui/main_window.py
  Purpose: Tkinter GUI with:
    - live metrics
    - keyboard heatmap with mode toggles
    - shift-aware strain visualization
    - automatic lesson progression (streak rule)
    - one-click micro-drills
    - drill text colored/segmented by difficulty in the UI
  Reliability:
    - Enforces per-tick consistency:
        error_mask = recompute(prompt, typed)
        len(error_mask) == len(typed)
        len(latency) == len(typed)
    - Calls TypingAnalyzer.compute_live using kwargs ONLY (matches utils/analysis.py)
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk, messagebox
import logging
import time
from typing import List, Dict, Tuple

from utils.config import AppConfig
from utils.storage import Storage, SessionRecord
from utils.analysis import TypingAnalyzer
from utils.practice import PracticeEngine
from utils.ngram import build_ngram_deltas
from utils.lesson import LESSONS, next_lesson_id
from ui.keyboard_heatmap import KeyboardHeatmap


class MainWindow:
    def __init__(
        self,
        tk_root: tk.Tk,
        config: AppConfig,
        storage: Storage,
        practice: PracticeEngine,
        logger: logging.Logger,
    ) -> None:
        self._root = tk_root
        self._cfg = config
        self._storage = storage
        self._practice = practice
        self._logger = logger

        self._analyzer = TypingAnalyzer(wpm_word_len=self._cfg.typing.wpm_word_len)

        # NOTE: self._prompt is always the *clean* prompt (markers stripped)
        self._prompt: str = ""
        self._start_ms: int = 0
        self._last_key_ms: int = 0
        self._per_index_latency_ms: List[int] = []
        self._error_mask: List[bool] = []
        self._active_lesson_id: str = "mixed"
        self._prev_typed_len: int = 0

        # Shift session counters
        self._shift_required: int = 0
        self._shift_missing: int = 0
        self._shift_left_load: int = 0
        self._shift_right_load: int = 0

        # UI vars
        self._wpm_var = tk.StringVar(value="WPM: 0.0")
        self._acc_var = tk.StringVar(value="Accuracy: 100.0%")
        self._err_var = tk.StringVar(value="Errors: 0")
        self._time_var = tk.StringVar(value="Time: 0.0s")
        self._weak_var = tk.StringVar(value="Weak chars: (loading...)")
        self._weak_ng_var = tk.StringVar(value="Weak n-grams: (loading...)")
        self._lesson_var = tk.StringVar(value="mixed")
        self._heatmap_mode = tk.StringVar(value="combined")  # combined|accuracy|latency|shift

        self._update_job = None

    def mount(self) -> None:
        self._build_layout()
        self._load_new_prompt(custom=None)
        self._refresh_summary()
        self._schedule_metrics_update()

    # ---------- UI Construction ----------
    def _build_layout(self) -> None:
        font = (self._cfg.ui.font_family, self._cfg.ui.font_size)

        top = ttk.Frame(self._root, padding=10)
        top.pack(fill=tk.BOTH, expand=True)

        # Controls row
        controls = ttk.Frame(top)
        controls.pack(fill=tk.X)

        ttk.Label(controls, text="Lesson:").pack(side=tk.LEFT, padx=(0, 6))
        lesson_ids = list(LESSONS.keys())
        self._lesson_combo = ttk.Combobox(
            controls,
            textvariable=self._lesson_var,
            values=lesson_ids,
            state="readonly",
            width=18,
        )
        self._lesson_combo.pack(side=tk.LEFT, padx=(0, 10))
        self._lesson_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_lesson_changed())

        ttk.Button(controls, text="New Prompt (Adaptive)", command=self._on_new_prompt).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(controls, text="Use Custom Text", command=self._on_use_custom).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(controls, text="Reset Progress", command=self._on_reset_progress).pack(side=tk.LEFT, padx=(0, 8))

        # Weakness labels
        rhs = ttk.Frame(controls)
        rhs.pack(side=tk.RIGHT)
        ttk.Label(rhs, textvariable=self._weak_ng_var).pack(anchor="e")
        ttk.Label(rhs, textvariable=self._weak_var).pack(anchor="e")

        # Custom text entry
        custom_frame = ttk.LabelFrame(top, text="Custom text block (optional)", padding=8)
        custom_frame.pack(fill=tk.X, pady=(10, 10))
        self._custom_entry = tk.Text(custom_frame, height=4, wrap="word", font=font)
        self._custom_entry.pack(fill=tk.X, expand=False)

        # Main area: left prompt+input, right heatmap+buttons
        main = ttk.Frame(top)
        main.pack(fill=tk.BOTH, expand=True)

        left_stack = ttk.Frame(main)
        left_stack.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))

        prompt_box = ttk.LabelFrame(left_stack, text="Prompt (read-only)", padding=8)
        prompt_box.pack(fill=tk.BOTH, expand=True)

        self._prompt_text = tk.Text(prompt_box, wrap="word", height=14, font=font)
        self._prompt_text.pack(fill=tk.BOTH, expand=True)
        self._prompt_text.configure(state="disabled")

        # Difficulty segmentation tags (backgrounds)
        self._prompt_text.tag_configure("easy", background="#e7f7ea")
        self._prompt_text.tag_configure("med", background="#fff6db")
        self._prompt_text.tag_configure("hard", background="#ffe1e1")

        # Per-character correctness tags
        self._prompt_text.tag_configure("ok", underline=False)
        self._prompt_text.tag_configure("bad", underline=True)
        self._prompt_text.tag_configure("cursor", underline=True)

        input_box = ttk.LabelFrame(left_stack, text="Type here", padding=8)
        input_box.pack(fill=tk.BOTH, expand=True, pady=(10, 0))

        self._input_text = tk.Text(input_box, wrap="word", height=10, font=font)
        self._input_text.pack(fill=tk.BOTH, expand=True)
        self._input_text.bind("<KeyRelease>", self._on_key_release)

        # Right: Heatmap + toggles + drills
        right = ttk.LabelFrame(main, text="Keyboard heatmap", padding=8)
        right.pack(side=tk.LEFT, fill=tk.Y)

        # Heatmap mode toggles
        modes = ttk.Frame(right)
        modes.pack(fill=tk.X, pady=(0, 6))
        for lbl, val in [("Combined", "combined"), ("Accuracy", "accuracy"), ("Latency", "latency"), ("Shift", "shift")]:
            ttk.Radiobutton(
                modes,
                text=lbl,
                value=val,
                variable=self._heatmap_mode,
                command=self._on_heatmap_mode_changed,
            ).pack(side=tk.LEFT, padx=(0, 6))

        self._heatmap = KeyboardHeatmap(right)
        self._heatmap.mount()

        drills = ttk.LabelFrame(right, text="Next drills", padding=8)
        drills.pack(fill=tk.X, pady=(8, 0))

        ttk.Button(drills, text="Weak keys (chars)", command=self._on_drill_weak_chars).pack(fill=tk.X, pady=(0, 6))
        ttk.Button(drills, text="Weak transitions (n-grams)", command=self._on_drill_weak_ngrams).pack(fill=tk.X, pady=(0, 6))
        ttk.Button(drills, text="Numbers drill", command=self._on_drill_numbers).pack(fill=tk.X, pady=(0, 6))
        ttk.Button(drills, text="Punctuation drill", command=self._on_drill_punct).pack(fill=tk.X)

        # Metrics bar
        metrics = ttk.Frame(top)
        metrics.pack(fill=tk.X, pady=(10, 0))
        ttk.Label(metrics, textvariable=self._wpm_var).pack(side=tk.LEFT, padx=(0, 18))
        ttk.Label(metrics, textvariable=self._acc_var).pack(side=tk.LEFT, padx=(0, 18))
        ttk.Label(metrics, textvariable=self._err_var).pack(side=tk.LEFT, padx=(0, 18))
        ttk.Label(metrics, textvariable=self._time_var).pack(side=tk.LEFT, padx=(0, 18))

        # Summary panel
        summary = ttk.LabelFrame(top, text="Progress summary", padding=8)
        summary.pack(fill=tk.BOTH, expand=False, pady=(10, 0))

        self._summary_lbl = ttk.Label(summary, text="(loading...)")
        self._summary_lbl.pack(anchor="w")

    # ---------- Controls ----------
    def _on_heatmap_mode_changed(self) -> None:
        mode = self._heatmap_mode.get()
        self._heatmap.set_mode(mode)  # type: ignore[arg-type]

    def _on_lesson_changed(self) -> None:
        self._active_lesson_id = self._lesson_var.get() or "mixed"
        self._load_new_prompt(custom=None)

    def _on_new_prompt(self) -> None:
        self._load_new_prompt(custom=None)

    def _on_use_custom(self) -> None:
        custom = self._custom_entry.get("1.0", tk.END).strip()
        if not custom:
            messagebox.showinfo("Custom text", "Paste a text block first (or use New Prompt).")
            return
        self._load_new_prompt(custom=custom)

    def _on_reset_progress(self) -> None:
        if not messagebox.askyesno("Reset progress", "This will erase stored sessions and weakness stats. Continue?"):
            return
        self._storage.reset_all()
        self._logger.warning("All progress reset")
        self._refresh_summary()
        self._load_new_prompt(custom=None)

    # Micro-drills
    def _on_drill_weak_chars(self) -> None:
        prompt = self._practice.micro_drill_weak_chars(self._active_lesson_id)
        self._load_new_prompt(custom=prompt)

    def _on_drill_weak_ngrams(self) -> None:
        prompt = self._practice.micro_drill_weak_ngrams(self._active_lesson_id)
        self._load_new_prompt(custom=prompt)

    def _on_drill_numbers(self) -> None:
        prompt = self._practice.micro_drill_numbers(self._active_lesson_id)
        self._load_new_prompt(custom=prompt)

    def _on_drill_punct(self) -> None:
        prompt = self._practice.micro_drill_punctuation(self._active_lesson_id)
        self._load_new_prompt(custom=prompt)

    # ---------- Prompt lifecycle ----------
    def _load_new_prompt(self, custom: str | None) -> None:
        plan = self._practice.next_prompt(lesson_id=self._active_lesson_id, custom_text=custom)

        clean_prompt, line_tags = self._parse_prompt_markers(plan.prompt)
        self._prompt = clean_prompt

        weak_preview = "".join(plan.weak_chars[:12]) if plan.weak_chars else "(none yet)"
        weak_ng = ", ".join(plan.weak_ngrams[:6]) if plan.weak_ngrams else "(none yet)"
        self._weak_var.set(f"Weak chars: {weak_preview}")
        self._weak_ng_var.set(f"Weak n-grams: {weak_ng}")

        self._reset_session_state()

        # Clear input early to avoid stale typed vs new prompt collisions
        self._input_text.delete("1.0", tk.END)

        self._insert_prompt_with_difficulty_tags(self._prompt, line_tags)

        # Hard sync (typed is empty after delete)
        self._sync_state_to_typed(self._get_typed())
        self._render_prompt_marks()

        self._input_text.focus_set()

    def _reset_session_state(self) -> None:
        self._start_ms = int(time.time() * 1000)
        self._last_key_ms = self._start_ms
        self._per_index_latency_ms = []
        self._error_mask = []
        self._prev_typed_len = 0

        self._shift_required = 0
        self._shift_missing = 0
        self._shift_left_load = 0
        self._shift_right_load = 0

        self._wpm_var.set("WPM: 0.0")
        self._acc_var.set("Accuracy: 100.0%")
        self._err_var.set("Errors: 0")
        self._time_var.set("Time: 0.0s")

    # ---------- Marker parsing + insertion ----------
    @staticmethod
    def _parse_prompt_markers(raw: str) -> Tuple[str, List[str | None]]:
        raw = (raw or "").replace("\r\n", "\n").rstrip("\n")
        lines = raw.split("\n") if raw else [""]
        clean_lines: List[str] = []
        tags: List[str | None] = []

        for line in lines:
            tag: str | None = None
            txt = line
            if txt.startswith("[E] "):
                tag, txt = "easy", txt[4:]
            elif txt.startswith("[M] "):
                tag, txt = "med", txt[4:]
            elif txt.startswith("[H] "):
                tag, txt = "hard", txt[4:]
            clean_lines.append(txt)
            tags.append(tag)

        return ("\n".join(clean_lines), tags)

    def _insert_prompt_with_difficulty_tags(self, clean_prompt: str, line_tags: List[str | None]) -> None:
        self._prompt_text.configure(state="normal")
        self._prompt_text.delete("1.0", tk.END)

        lines = clean_prompt.split("\n") if clean_prompt else [""]
        if len(line_tags) != len(lines):
            line_tags = [None] * len(lines)

        for i, line in enumerate(lines, start=1):
            self._prompt_text.insert(tk.END, line)
            tag = line_tags[i - 1]
            if tag:
                self._prompt_text.tag_add(tag, f"{i}.0", f"{i}.end")
            if i < len(lines):
                self._prompt_text.insert(tk.END, "\n")

        self._prompt_text.configure(state="disabled")

    # ---------- Typing events ----------
    def _on_key_release(self, evt: tk.Event) -> None:
        typed = self._get_typed()
        now = int(time.time() * 1000)

        prev_len = self._prev_typed_len
        new_len = len(typed)

        # Keep latency aligned to typed length
        self._sync_latency_to_typed(new_len)

        # Only attribute latency + shift stats on insertions
        if new_len > prev_len:
            idx = new_len - 1
            lat = max(0, now - self._last_key_ms)
            self._per_index_latency_ms[idx] = lat

            shift_pressed = bool(getattr(evt, "state", 0) & 0x0001)
            self._update_shift_counters(typed, idx, shift_pressed)

        self._last_key_ms = now
        self._prev_typed_len = new_len

        # Mandatory: recompute error mask each key event
        self._sync_state_to_typed(typed)

        self._render_prompt_marks()
        self._update_live_heatmap(typed)
        self._maybe_finish(typed)

    def _get_typed(self) -> str:
        return self._input_text.get("1.0", tk.END).replace("\r\n", "\n").rstrip("\n")

    def _sync_state_to_typed(self, typed: str) -> None:
        # Enforce consistent lengths
        self._sync_latency_to_typed(len(typed))

        # Recompute mask so it always matches typed length
        self._error_mask = []
        n = min(len(typed), len(self._prompt))
        for i in range(n):
            self._error_mask.append(typed[i] != self._prompt[i])
        if len(typed) > n:
            self._error_mask.extend([True] * (len(typed) - n))

    def _sync_latency_to_typed(self, typed_len: int) -> None:
        if len(self._per_index_latency_ms) < typed_len:
            self._per_index_latency_ms.extend([0] * (typed_len - len(self._per_index_latency_ms)))
        elif len(self._per_index_latency_ms) > typed_len:
            self._per_index_latency_ms = self._per_index_latency_ms[:typed_len]

    def _update_shift_counters(self, typed: str, idx: int, shift_pressed: bool) -> None:
        if idx < 0 or idx >= len(self._prompt) or idx >= len(typed):
            return
        expected = self._prompt[idx]
        if expected in ("\n", "\r", "\t"):
            return

        if KeyboardHeatmap.requires_shift(expected):
            self._shift_required += 1
            if not shift_pressed:
                self._shift_missing += 1
            side = KeyboardHeatmap.recommended_shift_side(expected)
            if side == "L":
                self._shift_left_load += 1
            elif side == "R":
                self._shift_right_load += 1

    # ---------- Prompt rendering ----------
    def _render_prompt_marks(self) -> None:
        self._prompt_text.configure(state="normal")
        self._prompt_text.tag_remove("ok", "1.0", tk.END)
        self._prompt_text.tag_remove("bad", "1.0", tk.END)
        self._prompt_text.tag_remove("cursor", "1.0", tk.END)

        typed = self._get_typed()
        self._sync_state_to_typed(typed)

        n = min(len(typed), len(self._prompt))
        for i in range(n):
            tag = "bad" if self._error_mask[i] else "ok"
            self._tag_char(self._prompt_text, i, tag)

        if self._prompt:
            cursor_i = min(len(typed), max(0, len(self._prompt) - 1))
            self._tag_char(self._prompt_text, cursor_i, "cursor")

        self._prompt_text.configure(state="disabled")

    @staticmethod
    def _tag_char(text_widget: tk.Text, index_0: int, tag: str) -> None:
        start = f"1.0 + {index_0} chars"
        end = f"1.0 + {index_0 + 1} chars"
        text_widget.tag_add(tag, start, end)

    # ---------- Heatmap updates ----------
    def _update_live_heatmap(self, typed: str) -> None:
        n = min(len(typed), len(self._prompt))
        per_key_err: Dict[str, int] = {}
        per_key_lat: Dict[str, int] = {}
        per_key_attempt: Dict[str, int] = {}

        for i in range(n):
            expected = self._prompt[i]
            if expected in ("\n", "\r", "\t"):
                continue
            per_key_attempt[expected] = per_key_attempt.get(expected, 0) + 1
            per_key_lat[expected] = per_key_lat.get(expected, 0) + max(0, self._per_index_latency_ms[i])
            if self._error_mask[i]:
                per_key_err[expected] = per_key_err.get(expected, 0) + 1

        self._heatmap.update_session_overlay(
            per_key_attempt,
            per_key_err,
            per_key_lat,
            shift_required=self._shift_required,
            shift_missing=self._shift_missing,
            shift_left_load=self._shift_left_load,
            shift_right_load=self._shift_right_load,
        )

    def _refresh_heatmap_from_db(self) -> None:
        stats = self._storage.get_char_stats()
        self._heatmap.update_from_stats(stats)

    # ---------- Completion ----------
    def _maybe_finish(self, typed: str) -> None:
        if len(typed) < len(self._prompt):
            return

        self._sync_state_to_typed(typed)
        metrics = self._analyzer.compute_live(
            prompt=self._prompt,
            typed=typed,
            start_ms=self._start_ms,
            error_mask=self._error_mask,
            per_index_latency_ms=self._per_index_latency_ms,
        )

        advanced = False
        new_lesson = None

        if metrics.typed_len >= self._cfg.typing.min_session_chars:
            ts_unix = int(time.time())

            rec = SessionRecord(
                ts_unix=ts_unix,
                prompt_len=metrics.prompt_len,
                typed_len=metrics.typed_len,
                elapsed_ms=metrics.elapsed_ms,
                wpm=metrics.wpm,
                accuracy=metrics.accuracy,
                errors=metrics.errors,
                lesson_id=self._active_lesson_id,
            )
            self._storage.insert_session(rec)

            char_deltas = self._analyzer.build_char_deltas(
                prompt=self._prompt,
                typed=typed,
                per_index_latency_ms=self._per_index_latency_ms,
                error_mask=self._error_mask,
            )
            self._storage.upsert_char_stats(char_deltas)

            ngram_deltas = build_ngram_deltas(
                prompt=self._prompt,
                typed=typed,
                per_index_latency_ms=self._per_index_latency_ms,
                error_mask=self._error_mask,
            )
            self._storage.upsert_ngram_stats(ngram_deltas)

            self._storage.upsert_lesson_progress(
                lesson_id=self._active_lesson_id,
                wpm=metrics.wpm,
                accuracy=metrics.accuracy,
                ts_unix=ts_unix,
            )

            if self._cfg.progression.enabled:
                advanced, new_lesson = self._maybe_advance_lesson()

            self._logger.info(
                "Session saved lesson=%s wpm=%.2f acc=%.2f err=%d shift_req=%d shift_miss=%d",
                self._active_lesson_id, metrics.wpm, metrics.accuracy, metrics.errors,
                self._shift_required, self._shift_missing
            )

        self._refresh_summary()
        self._refresh_heatmap_from_db()

        msg = (
            f"Lesson: {self._active_lesson_id}\n"
            f"WPM: {metrics.wpm:.1f}\nAccuracy: {metrics.accuracy:.1f}%\nErrors: {metrics.errors}\n"
            f"Shift required: {self._shift_required} | Shift misses: {self._shift_missing}\n\n"
        )
        if advanced and new_lesson:
            msg += f"✅ Advanced to next lesson: {new_lesson}\n\n"
        msg += "Next prompt adapts to weak keys and weak n-grams."

        messagebox.showinfo("Session complete", msg)

        if advanced and new_lesson:
            self._active_lesson_id = new_lesson
            self._lesson_var.set(new_lesson)

        self._load_new_prompt(custom=None)

    def _maybe_advance_lesson(self) -> tuple[bool, str | None]:
        N = max(1, int(self._cfg.progression.advance_streak))
        min_acc = float(self._cfg.progression.min_accuracy)
        min_wpm = float(self._cfg.progression.min_wpm)

        recent = self._storage.get_recent_sessions_for_lesson(self._active_lesson_id, limit=N)
        if len(recent) < N:
            return (False, None)

        for s in recent:
            if s.accuracy < min_acc:
                return (False, None)
            if min_wpm > 0.0 and s.wpm < min_wpm:
                return (False, None)

        nxt = next_lesson_id(self._active_lesson_id)
        if not nxt:
            return (False, None)
        return (True, nxt)

    # ---------- Live metrics updater ----------
    def _schedule_metrics_update(self) -> None:
        hz = max(2, int(self._cfg.typing.target_update_hz))
        delay_ms = int(1000 / hz)

        def tick() -> None:
            try:
                self._update_live_metrics()
            finally:
                self._update_job = self._root.after(delay_ms, tick)

        tick()

    def _update_live_metrics(self) -> None:
        typed = self._get_typed()
        self._sync_state_to_typed(typed)

        metrics = self._analyzer.compute_live(
            prompt=self._prompt,
            typed=typed,
            start_ms=self._start_ms,
            error_mask=self._error_mask,
            per_index_latency_ms=self._per_index_latency_ms,
        )

        self._wpm_var.set(f"WPM: {metrics.wpm:.1f}")
        self._acc_var.set(f"Accuracy: {metrics.accuracy:.1f}%")
        self._err_var.set(f"Errors: {metrics.errors}")
        self._time_var.set(f"Time: {metrics.elapsed_ms / 1000.0:.1f}s")

    def _refresh_summary(self) -> None:
        summary = self._storage.get_summary()
        weak = self._practice.get_weak_chars(self._active_lesson_id)
        weak_ng = self._practice.get_weak_ngrams(self._active_lesson_id)

        self._summary_lbl.configure(
            text=(
                f"Sessions: {int(summary['sessions'])} | "
                f"Avg WPM: {summary['avg_wpm']:.1f} | "
                f"Avg Accuracy: {summary['avg_accuracy']:.1f}% | "
                f"Total Errors: {int(summary['total_errors'])}\n"
                f"Current weak chars: {(''.join(weak[:20]) if weak else '(none yet)')}\n"
                f"Current weak n-grams: {(', '.join(weak_ng[:10]) if weak_ng else '(none yet)')}\n"
                f"Progression rule: advance after {self._cfg.progression.advance_streak} sessions "
                f"≥ {self._cfg.progression.min_accuracy:.1f}% accuracy"
                f"{'' if self._cfg.progression.min_wpm <= 0 else f' and ≥ {self._cfg.progression.min_wpm:.1f} WPM'}."
            )
        )

        self._refresh_heatmap_from_db()
