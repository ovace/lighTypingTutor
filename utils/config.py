"""
Metadata:
  File: utils/config.py
  Purpose: Typed configuration loader
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json


@dataclass(frozen=True)
class UIConfig:
    font_family: str
    font_size: int


@dataclass(frozen=True)
class TypingConfig:
    wpm_word_len: int
    target_update_hz: int
    min_session_chars: int


@dataclass(frozen=True)
class AdaptiveConfig:
    weak_char_count: int
    drill_repeat: int
    mix_drill_ratio: float
    max_prompt_chars: int


@dataclass(frozen=True)
class ProgressionConfig:
    enabled: bool
    advance_streak: int
    min_accuracy: float
    min_wpm: float


@dataclass(frozen=True)
class AppConfig:
    app_name: str
    db_path: str
    log_dir: str
    diagnostics: bool
    ui: UIConfig
    typing: TypingConfig
    adaptive: AdaptiveConfig
    progression: ProgressionConfig


def load_config(path: Path) -> AppConfig:
    data = json.loads(path.read_text(encoding="utf-8"))

    ui = UIConfig(**data["ui"])
    typing = TypingConfig(**data["typing"])
    adaptive = AdaptiveConfig(**data["adaptive"])

    prog_raw = data.get("progression", {})
    progression = ProgressionConfig(
        enabled=bool(prog_raw.get("enabled", True)),
        advance_streak=int(prog_raw.get("advance_streak", 3)),
        min_accuracy=float(prog_raw.get("min_accuracy", 95.0)),
        min_wpm=float(prog_raw.get("min_wpm", 0.0)),
    )

    return AppConfig(
        app_name=data["app_name"],
        db_path=data["db_path"],
        log_dir=data["log_dir"],
        diagnostics=bool(data.get("diagnostics", False)),
        ui=ui,
        typing=typing,
        adaptive=adaptive,
        progression=progression,
    )
