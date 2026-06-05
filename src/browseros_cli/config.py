"""CLI configuration models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .interfaces import BackendDriver


@dataclass(slots=True)
class GlobalConfig:
    """Global runtime options parsed from CLI."""

    json_output: bool = False
    endpoint: str | None = None
    timeout: float = 30.0
    verbose: bool = False
    debug: bool = False
    backend: BackendDriver | None = field(default=None, repr=False, compare=False)
