from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class CliError(Exception):
    error_code: str
    message: str
    exit_code: int | None = None
    suggestion: str | None = None

    def __str__(self) -> str:
        return self.message
