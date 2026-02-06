"""
Metadata:
  File: utils/logger.py
  Purpose: Logging with rotation + diagnostics toggle
  Behavior:
    - Writes to logs/<app>.log
    - Archives prior run log to logs/archive/<app>_YYYYmmdd_HHMMSS.log if present
"""

from __future__ import annotations

import logging
from pathlib import Path
from datetime import datetime
import shutil


def _archive_previous_log(log_file: Path, archive_dir: Path) -> None:
    if not log_file.exists():
        return
    archive_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    archived = archive_dir / f"{log_file.stem}_{ts}{log_file.suffix}"
    shutil.move(str(log_file), str(archived))


def build_logger(app_name: str, log_dir: Path, diagnostics: bool) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"{app_name}.log"
    _archive_previous_log(log_file, log_dir / "archive")

    logger = logging.getLogger(app_name)
    logger.setLevel(logging.DEBUG if diagnostics else logging.INFO)
    logger.handlers.clear()
    logger.propagate = False

    fmt = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setLevel(logging.DEBUG if diagnostics else logging.INFO)
    fh.setFormatter(fmt)

    ch = logging.StreamHandler()
    ch.setLevel(logging.DEBUG if diagnostics else logging.INFO)
    ch.setFormatter(fmt)

    logger.addHandler(fh)
    logger.addHandler(ch)
    return logger
