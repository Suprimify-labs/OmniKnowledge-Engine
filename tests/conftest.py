from __future__ import annotations

import sys
from pathlib import Path


def pytest_configure():
    # Ensure `backend/` is importable as top-level (app/, ml/).
    root = Path(__file__).resolve().parents[1]
    backend = root / "backend"
    sys.path.insert(0, str(backend))

