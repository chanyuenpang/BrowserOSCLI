"""Driver-layer error hierarchy with actionable diagnostics.

Each error class carries an optional ``tool`` name for observability
and an ``actionable_hint`` for user guidance.
"""

from __future__ import annotations

from typing import Any


class DriverError(RuntimeError):
    """Base class for driver-level failures.

    Attributes:
        tool: The MCP tool or operation that triggered the error (if known).
        details: Arbitrary diagnostic payload.
    """

    def __init__(
        self,
        message: str,
        *,
        tool: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.tool: str | None = tool
        self.details: dict[str, Any] | None = details


class NotReadyError(DriverError):
    """Raised when backend/session is not ready."""


class LaunchFailedError(DriverError):
    """Raised when backend process cannot be started."""


class SessionCreateError(DriverError):
    """Raised when MCP session initialization or probing fails."""


class SubprocessCrashError(DriverError):
    """Raised when the backend subprocess exits with a non-zero code or is killed.

    Captures exit_code and a tail of stderr for post-mortem diagnostics.
    """

    def __init__(
        self,
        message: str,
        *,
        exit_code: int | None = None,
        stderr_tail: str | None = None,
        tool: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        merged: dict[str, Any] = {**(details or {})}
        if exit_code is not None:
            merged["exit_code"] = exit_code
        if stderr_tail:
            merged["stderr_tail"] = stderr_tail[-500:]
        super().__init__(message, tool=tool, details=merged or None)
        self.exit_code: int | None = exit_code
        self.stderr_tail: str | None = stderr_tail


class TransportBrokenError(DriverError):
    """Raised when the transport layer fails (broken pipe, process death, etc.)."""
