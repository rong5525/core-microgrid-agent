from __future__ import annotations

import sys
from pathlib import Path


def app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def ensure_runtime(root: Path) -> None:
    for relative in ("runtime", "runtime/uploads", "runtime/models", "logs"):
        (root / relative).mkdir(parents=True, exist_ok=True)

