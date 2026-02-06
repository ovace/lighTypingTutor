"""
Metadata:
  File: tests/helpers.py
  Purpose: Shared helpers for test suite
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import tempfile
import logging

from utils.config import AppConfig, UIConfig, TypingConfig, AdaptiveConfig, ProgressionConfig
from utils.storage import Storage


@dataclass
class TestContext:
    tmpdir: Path
    config: AppConfig
    logger: logging.Logger
    storage: Storage


def make_test_logger(name: str = "typing_tutor_test") -> logging.Logger:
    logger = logging.getLogger(name)
    # Avoid duplicate handlers across tests
    if not logger.handlers:
        logger.setLevel(logging.DEBUG)
        h = logging.StreamHandler()
        h.setLevel(logging.DEBUG)
        fmt = logging.Formatter("[%(levelname)s] %(message)s")
        h.setFormatter(fmt)
        logger.addHandler(h)
    return logger


def make_test_config(tmpdir: Path) -> AppConfig:
    return AppConfig(
        app_name="TypingTutorTest",
        db_path=str(tmpdir / "typing_tutor_test.db"),
        log_dir=str(tmpdir / "logs"),
        diagnostics=True,
        ui=UIConfig(font_family="Segoe UI", font_size=11),
        typing=TypingConfig(wpm_word_len=5, target_update_hz=5, min_session_chars=1),
        adaptive=AdaptiveConfig(
            weak_char_count=8,
            drill_repeat=18,
            mix_drill_ratio=0.55,
            max_prompt_chars=400,
        ),
        progression=ProgressionConfig(
            enabled=True,
            advance_streak=3,
            min_accuracy=95.0,
            min_wpm=0.0,
        ),
    )


def make_test_context() -> TestContext:
    tmp = Path(tempfile.mkdtemp(prefix="typing_tutor_tests_"))
    (tmp / "logs").mkdir(parents=True, exist_ok=True)

    logger = make_test_logger()
    cfg = make_test_config(tmp)

    storage = Storage(db_path=Path(cfg.db_path), logger=logger)
    storage.initialize()

    return TestContext(tmpdir=tmp, config=cfg, logger=logger, storage=storage)
