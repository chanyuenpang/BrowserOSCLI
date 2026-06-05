from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class DriverOptions:
    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] | None = None
    cwd: str | Path | None = None
    timeout: float = 30.0
    backend_name: str = "browseros-mcp"


@dataclass(slots=True)
class EnsureReadyOptions:
    probe_with_list_tools: bool = True


@dataclass(slots=True)
class SessionHandle:
    initialized: bool = False
    ready: bool = False
    last_error: str | None = None
    last_ready_at: datetime | None = None


@dataclass(slots=True)
class ProcessHandle:
    pid: int | None = None
    running: bool = False
    started_at: datetime | None = None
    exit_code: int | None = None


@dataclass(slots=True)
class DriverResult:
    ok: bool
    message: str = ""
    data: Any = None
