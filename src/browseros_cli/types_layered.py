from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass(slots=True)
class BackendConfig:
    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    cwd: str | Path | None = None
    transport: str = "stdio"
    timeout: float = 30.0
    auto_restart: bool = False


@dataclass(slots=True)
class Config:
    backend: BackendConfig


@dataclass(slots=True)
class BackendStatus:
    pid: int | None = None
    running: bool = False
    state: str = "stopped"
    last_message_at: datetime | None = None
    exit_code: int | None = None
    error: str | None = None


@dataclass(slots=True)
class ToolInfo:
    name: str
    description: str | None = None
    input_schema: dict | None = None


@dataclass(slots=True)
class CommandContext:
    config: Config
    driver: "BackendDriver"
