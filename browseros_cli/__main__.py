"""Dev-mode launcher that resolves through the src-backed compatibility package."""

from __future__ import annotations

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
