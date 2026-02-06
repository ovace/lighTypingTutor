from __future__ import annotations

import unittest

from tests.helpers import make_test_context

# These imports may fail in minimal environments; handle gracefully
try:
    import tkinter as tk
    from ui.main_window import MainWindow
    from utils.practice import PracticeEngine
except Exception:  # pragma: no cover
    tk = None
    MainWindow = None
    PracticeEngine = None


class TestUISmoke(unittest.TestCase):
    def test_ui_can_initialize(self) -> None:
        if tk is None or MainWindow is None or PracticeEngine is None:
            self.skipTest("Tkinter/UI not available in this environment")

        ctx = make_test_context()
        root = tk.Tk()
        root.withdraw()  # avoid visible window during tests

        practice = PracticeEngine(ctx.config, ctx.storage, ctx.logger)
        mw = MainWindow(root, ctx.config, ctx.storage, practice, ctx.logger)
        mw.mount()

        # If mount succeeded, that's our smoke test
        root.destroy()
