"""Compatibility shim that forwards the top-level package to ``src/browseros_cli``."""

from __future__ import annotations

from pathlib import Path

_src_pkg = Path(__file__).resolve().parent.parent / "src" / "browseros_cli"

if not _src_pkg.is_dir():
    raise ImportError(f"Missing src package directory: {_src_pkg}")

__path__ = [str(_src_pkg)]

from .cli import main  # noqa: E402

__all__ = ["main"]
