"""Pytest configuration: ensure src/browseros_cli takes priority over root shim."""

import importlib
import sys
from pathlib import Path

_src = str(Path(__file__).resolve().parent / "src")

# Remove cwd entries (which find the root browseros_cli/ shim)
_sys_path_clean = [p for p in sys.path if p not in ("", ".")]
sys.path.clear()
sys.path.append(_src)
sys.path.extend(_sys_path_clean)

importlib.invalidate_caches()
