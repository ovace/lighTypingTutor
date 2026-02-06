"""
Metadata:
  File: caller.py
  Purpose: Entry-point launcher (ProjectRoot)
  Clean Architecture: UI orchestration only
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure project root on sys.path
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import run_app


def main() -> int:
    run_app()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
