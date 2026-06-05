"""Error definitions, exit code mapping, and error wrapping for CLI."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

_logger = logging.getLogger(__name__)


# ── Error category constants ────────────────────────────────────────

CAT_TRANSPORT = "transport"
CAT_PROTOCOL = "protocol"
CAT_DRIVER = "driver"
CAT_SUBPROCESS = "subprocess"
CAT_VALIDATION = "validation"
CAT_CONFIG = "config"
CAT_INTERNAL = "internal"
CAT_NETWORK = "network"
CAT_REMOTE = "remote"
CAT_TIMEOUT = "timeout"


# ── Actionable hints per error code ────────────────────────────────

ERROR_HINTS: dict[str, str] = {
    "timeout": "The request timed out. Verify the MCP backend is responsive (try browseros-cli health). Consider increasing --timeout.",
    "network_error": "Cannot reach the BrowserOS MCP endpoint. Check the endpoint URL or verify BrowserOS is running (default: http://127.0.0.1:9201/mcp).",
    "protocol_error": "The MCP endpoint returned an unexpected response. Check endpoint compatibility.",
    "remote_error": "The remote tool reported an error. Check the tool parameters and backend state.",
    "response_invalid": "The MCP response format is invalid. Check backend logs and verify it returns MCP-compliant JSON.",
    "subprocess_crash": "The legacy compatibility backend crashed unexpectedly. BrowserOS MCP is the primary path; verify BrowserOS is running, or retry the explicit compatibility path if you intentionally use it.",
    "launch_failed": "browseros-cli could not start the legacy compatibility backend. BrowserOS MCP is now the default path; check BrowserOS first, and only debug local Node/npx if you intentionally rely on the compatibility fallback.",
    "session_create_error": "browseros-cli reached a backend but the MCP handshake did not complete. Verify the BrowserOS MCP endpoint (default: http://127.0.0.1:9201/mcp) and run 'browseros-cli doctor' for diagnosis.",
    "not_ready": "browseros-cli could not get BrowserOS MCP ready yet. Verify the endpoint is live, then try 'browseros-cli doctor' for diagnosis.",
    "transport_closed": "The backend connection closed unexpectedly while browseros-cli was using it. If you are on the default path, verify BrowserOS MCP health; otherwise check the explicit compatibility backend you selected.",
    "jsonrpc_timeout": "The MCP backend took too long to respond. Verify BrowserOS MCP health or retry with a larger --timeout.",
    "validation_error": "Invalid arguments provided. Check the command usage with --help.",
    "command_not_found": "Unknown command. Run 'browseros-cli --help' to see available commands.",
    "config_invalid": "Configuration is invalid. Check your settings.",
    "internal_error": "An unexpected internal error occurred. This may be a bug. Check debug logs for details.",
}


# ── Exception classes ──────────────────────────────────────────────

class CLIError(Exception):
    """Base CLI exception with stable code, user-facing message, and optional hint."""

    code: str = "unknown_error"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        hint: str | None = None,
        details: dict[str, Any] | None = None,
        category: str | None = None,
    ) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code
        self.message = message
        self.hint: str | None = hint
        self.details: dict[str, Any] | None = details
        self.category: str | None = category


class ValidationError(CLIError):
    code = "validation_error"


class CommandNotFoundError(CLIError):
    code = "command_not_found"


class SubprocessCrashError(CLIError):
    """Raised when the backend subprocess exits unexpectedly (non-zero or killed).

    Carries exit_code and optional stderr tail for diagnostics.
    """

    code = "subprocess_crash"

    def __init__(
        self,
        message: str,
        *,
        exit_code: int | None = None,
        stderr_tail: str | None = None,
        hint: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        merged_details: dict[str, Any] = {**(details or {})}
        if exit_code is not None:
            merged_details["exit_code"] = exit_code
        if stderr_tail:
            merged_details["stderr_tail"] = stderr_tail[-500:]
        super().__init__(
            message,
            code="subprocess_crash",
            hint=hint or ERROR_HINTS.get("subprocess_crash"),
            details=merged_details or None,
        )


class TransportError(CLIError):
    """Base for transport-layer failures."""

    code = "transport_error"


# ── Output payload ─────────────────────────────────────────────────

@dataclass(frozen=True, slots=True)
class ErrorPayload:
    code: str
    message: str
    category: str | None = None
    tool: str | None = None
    hint: str | None = None
    details: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.category is not None:
            payload["category"] = self.category
        if self.tool is not None:
            payload["tool"] = self.tool
        if self.hint is not None:
            payload["hint"] = self.hint
        if self.details is not None:
            payload["details"] = self.details
        return payload


# ── Exit code mapping ──────────────────────────────────────────────

EXIT_CODES: dict[str, int] = {
    "ok": 0,
    "validation_error": 2,
    "command_not_found": 3,
    "not_implemented": 4,
    "config_invalid": 5,
    "timeout": 6,
    "network_error": 7,
    "protocol_error": 8,
    "response_invalid": 9,
    "remote_error": 11,
    "internal_error": 10,
    "explicit_endpoint_not_ready": 7,
    "no_candidates": 7,
    "no_ready_endpoint": 7,
    "subprocess_crash": 12,
    "launch_failed": 13,
    "session_create_error": 14,
    "not_ready": 15,
    "transport_closed": 16,
    "jsonrpc_timeout": 6,
    "transport_error": 16,
    "unknown_error": 1,
}


def to_exit_code(error_code: str | None) -> int:
    if not error_code:
        return EXIT_CODES["unknown_error"]
    return EXIT_CODES.get(error_code, EXIT_CODES["unknown_error"])


# ── Error category resolution ──────────────────────────────────────

_CODE_CATEGORY: dict[str, str] = {
    "timeout": CAT_TIMEOUT,
    "jsonrpc_timeout": CAT_TIMEOUT,
    "network_error": CAT_NETWORK,
    "protocol_error": CAT_PROTOCOL,
    "response_invalid": CAT_PROTOCOL,
    "remote_error": CAT_REMOTE,
    "subprocess_crash": CAT_SUBPROCESS,
    "launch_failed": CAT_DRIVER,
    "session_create_error": CAT_DRIVER,
    "not_ready": CAT_DRIVER,
    "transport_closed": CAT_TRANSPORT,
    "transport_error": CAT_TRANSPORT,
    "validation_error": CAT_VALIDATION,
    "config_invalid": CAT_CONFIG,
    "internal_error": CAT_INTERNAL,
    "no_ready_endpoint": CAT_NETWORK,
    "explicit_endpoint_not_ready": CAT_NETWORK,
    "no_candidates": CAT_NETWORK,
    "not_implemented": CAT_CONFIG,
    "unknown_error": CAT_INTERNAL,
}


def category_for(code: str) -> str | None:
    """Return the error category for a given error code."""
    return _CODE_CATEGORY.get(code)


def resolve_hint(error_code: str, tool: str | None = None) -> str | None:
    """Resolve an actionable hint for a given error code."""
    return ERROR_HINTS.get(error_code)


# ── Unified error wrapping ─────────────────────────────────────────


def wrap_exception(
    exc: BaseException,
    *,
    command: str = "unknown",
    tool: str | None = None,
) -> CLIError:
    """Convert any exception into a CLIError with observability metadata.

    Handles three primary scenarios:
    1. Already a CLIError → returned as-is
    2. Transport/driver/protocol exception → mapped to appropriate CLIError
    3. Unknown exception → wrapped as internal_error

    The returned CLIError always carries: category, command context, tool name,
    and an actionable hint (when available).

    All wrapping events are logged at DEBUG level so that ``--debug`` mode
    surfaces the full exception chain without polluting normal output.
    """
    # Already wrapped
    if isinstance(exc, CLIError):
        _logger.debug(
            "wrap_exception: already CLIError | code=%s command=%s tool=%s",
            exc.code,
            command,
            tool,
        )
        return exc

    # Lazy imports to avoid circular dependencies at module level
    from .driver_errors import DriverError  # noqa: PLC0415
    from .jsonrpc import (  # noqa: PLC0415
        JsonRpcProtocolError,
        JsonRpcTimeoutError,
        JsonRpcTransportClosed,
    )

    extra_details: dict[str, Any] = {"command": command}
    if tool:
        extra_details["tool"] = tool

    exc_type_name = exc.__class__.__name__

    # ── Driver-layer exceptions ────────────────────────────────
    if isinstance(exc, DriverError):
        cls_name = exc.__class__.__name__
        driver_details: dict[str, Any] = {**extra_details, "driver_error_type": cls_name}
        if hasattr(exc, "exit_code"):
            driver_details["exit_code"] = exc.exit_code
        if hasattr(exc, "stderr_tail"):
            driver_details["stderr_tail"] = exc.stderr_tail

        if cls_name == "SubprocessCrashError":
            _logger.debug(
                "wrap_exception: wrapping driver SubprocessCrashError | "
                "exit_code=%s command=%s",
                getattr(exc, "exit_code", None),
                command,
            )
            return SubprocessCrashError(
                message=str(exc),
                exit_code=getattr(exc, "exit_code", None),
                stderr_tail=getattr(exc, "stderr_tail", None),
                hint=ERROR_HINTS.get("subprocess_crash"),
                details=driver_details,
            )

        code_map: dict[str, str] = {
            "NotReadyError": "not_ready",
            "LaunchFailedError": "launch_failed",
            "SessionCreateError": "session_create_error",
        }
        code = code_map.get(cls_name, "driver_error")
        _logger.debug(
            "wrap_exception: wrapping driver %s → code=%s command=%s",
            cls_name,
            code,
            command,
        )
        return CLIError(
            message=str(exc),
            code=code,
            hint=ERROR_HINTS.get(code),
            details=driver_details,
        )

    # ── Transport / JSON-RPC exceptions ─────────────────────────
    if isinstance(exc, JsonRpcTimeoutError):
        _logger.debug(
            "wrap_exception: wrapping JsonRpcTimeoutError → jsonrpc_timeout command=%s",
            command,
        )
        return CLIError(
            message=str(exc),
            code="jsonrpc_timeout",
            hint=ERROR_HINTS.get("jsonrpc_timeout"),
            details={**extra_details},
        )

    if isinstance(exc, JsonRpcTransportClosed):
        _logger.debug(
            "wrap_exception: wrapping JsonRpcTransportClosed → transport_closed command=%s",
            command,
        )
        return CLIError(
            message=str(exc),
            code="transport_closed",
            hint=ERROR_HINTS.get("transport_closed"),
            details={**extra_details},
        )

    if isinstance(exc, JsonRpcProtocolError):
        jsonrpc_code = getattr(exc, "code", None)
        protocol_details: dict[str, Any] = {**extra_details}
        if jsonrpc_code is not None:
            protocol_details["jsonrpc_code"] = jsonrpc_code
        _logger.debug(
            "wrap_exception: wrapping JsonRpcProtocolError(jsonrpc_code=%s) → protocol_error command=%s",
            jsonrpc_code,
            command,
        )
        return CLIError(
            message=str(exc),
            code="protocol_error",
            hint=ERROR_HINTS.get("protocol_error"),
            details=protocol_details,
        )

    # ── Generic / unknown exceptions ────────────────────────────
    _logger.debug(
        "wrap_exception: wrapping unknown %s → internal_error command=%s | %s",
        exc_type_name,
        command,
        exc,
    )
    return CLIError(
        message=str(exc),
        code="internal_error",
        hint=ERROR_HINTS.get("internal_error"),
        details={
            **extra_details,
            "exception_type": exc_type_name,
        },
    )
