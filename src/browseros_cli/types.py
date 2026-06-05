from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class HandlerResult:
    summary: str
    data: dict | list | None = None
    meta: dict | None = None
