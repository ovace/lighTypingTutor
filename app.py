"""
Metadata:
  File: app.py
  Purpose: Compose app services + start GUI
  Notes: Uses only standard library for resource-light runtime
"""

from __future__ import annotations

from pathlib import Path
import tkinter as tk

from utils.config import AppConfig, load_config
from utils.logger import build_logger
from utils.storage import Storage
from utils.practice import PracticeEngine
from ui.main_window import MainWindow


def run_app() -> None:
    root_dir = Path(__file__).resolve().parent
    config = load_config(root_dir / "config" / "app_config.json")

    logger = build_logger(
        app_name=config.app_name,
        log_dir=root_dir / config.log_dir,
        diagnostics=config.diagnostics,
    )
    logger.info("Starting application")

    db_path = root_dir / config.db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)

    storage = Storage(db_path=db_path, logger=logger)
    storage.initialize()

    practice = PracticeEngine(config=config, storage=storage, logger=logger)

    tk_root = tk.Tk()
    tk_root.title(config.app_name)
    tk_root.geometry("1020x720")

    MainWindow(
        tk_root=tk_root,
        config=config,
        storage=storage,
        practice=practice,
        logger=logger,
    ).mount()

    tk_root.mainloop()
