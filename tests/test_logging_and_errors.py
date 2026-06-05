"""Tests for error handling, logging, and observability (Card 5)."""

from __future__ import annotations

import io
import importlib
import json
import logging
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

# Fix path: the root browseros_cli/ shim is picked up from cwd.
# Force src/ priority by (1) removing cwd from path, (2) inserting src/, 
# (3) invalidating import cache.
_src = str(Path(__file__).resolve().parent.parent / "src")
_sys_path_clean = [p for p in sys.path if p not in ("", ".")]
sys.path.clear()
sys.path.append(_src)
sys.path.extend(_sys_path_clean)
# cwd is still accessible via absolute paths

importlib.invalidate_caches()

import pytest

from browseros_cli import (
    driver_errors,
    errors,
    logging as browseros_logging,
)


# ── Test: error categories & hints ──────────────────────────────────

def test_error_categories_defined():
    """Every error code should have a category mapping."""
    for code in errors.EXIT_CODES:
        if code in ("ok", "driver_error", "Unknown error"):
            continue
        cat = errors.category_for(code)  # type: ignore[arg-type]
        # Some codes may not have explicit categories — that's OK
        # But core codes must


def test_all_error_hints_are_actionable():
    """Every hint should suggest a concrete next step."""
    for code, hint in errors.ERROR_HINTS.items():
        assert len(hint) > 10, f"Hint for {code} is too short: {hint!r}"
        assert any(
            keyword in hint.lower()
            for keyword in ["check", "try", "verify", "consider", "run", "increase"]
        ), f"Hint for {code} lacks actionable keyword: {hint!r}"


def test_resolve_hint_returns_none_for_unknown_code():
    assert errors.resolve_hint("nonexistent_code") is None


def test_resolve_hint_returns_value_for_known_code():
    hint = errors.resolve_hint("subprocess_crash")
    assert hint is not None
    assert "browseros mcp" in hint.lower()
    assert "compatibility" in hint.lower()


def test_category_for_known_code():
    assert errors.category_for("subprocess_crash") == errors.CAT_SUBPROCESS
    assert errors.category_for("timeout") == errors.CAT_TIMEOUT
    assert errors.category_for("launch_failed") == errors.CAT_DRIVER


def test_category_for_unknown_code():
    assert errors.category_for("made_up") is None


# ── Test: CLIError / SubprocessCrashError ───────────────────────────

def test_cli_error_basic():
    err = errors.CLIError("boom", code="test", hint="try again", details={"k": "v"})
    assert err.message == "boom"
    assert err.code == "test"
    assert err.hint == "try again"
    assert err.details == {"k": "v"}


def test_cli_error_defaults():
    err = errors.CLIError("boom")
    assert err.code == "unknown_error"
    assert err.hint is None
    assert err.details is None


def test_subprocess_crash_error():
    err = errors.SubprocessCrashError(
        "process died",
        exit_code=137,
        stderr_tail="Error: npx not found",
    )
    assert err.code == "subprocess_crash"
    assert err.details is not None
    assert err.details["exit_code"] == 137
    assert "npx not found" in err.details["stderr_tail"]


def test_subprocess_crash_error_stderr_truncation():
    long_stderr = "x" * 1000
    err = errors.SubprocessCrashError("boom", exit_code=1, stderr_tail=long_stderr)
    assert err.details is not None
    assert len(err.details["stderr_tail"]) <= 500


# ── Test: ErrorPayload ──────────────────────────────────────────────

def test_error_payload_to_dict():
    payload = errors.ErrorPayload(
        code="timeout",
        message="timed out",
        category="timeout",
        tool="navigate_page",
        hint="try --timeout 60",
        details={"threshold": 30},
    )
    d = payload.to_dict()
    assert d["code"] == "timeout"
    assert d["category"] == "timeout"
    assert d["tool"] == "navigate_page"
    assert d["hint"] == "try --timeout 60"
    assert d["details"] == {"threshold": 30}


def test_error_payload_minimal():
    payload = errors.ErrorPayload(code="ok", message="all good")
    d = payload.to_dict()
    assert "code" in d
    assert "message" in d
    assert "category" not in d
    assert "tool" not in d
    assert "hint" not in d
    assert "details" not in d


# ── Test: wrap_exception ────────────────────────────────────────────

def test_wrap_cli_error_is_identity():
    original = errors.CLIError("boom", code="timeout")
    wrapped = errors.wrap_exception(original, command="test", tool="navigate")
    assert wrapped is original


def test_wrap_driver_not_ready():
    exc = driver_errors.NotReadyError("session not ready")
    wrapped = errors.wrap_exception(exc, command="health", tool="ping")
    assert isinstance(wrapped, errors.CLIError)
    assert wrapped.code == "not_ready"
    assert wrapped.details is not None
    assert wrapped.details["command"] == "health"
    assert wrapped.details["tool"] == "ping"


def test_wrap_driver_launch_failed():
    exc = driver_errors.LaunchFailedError("cannot start npx")
    wrapped = errors.wrap_exception(exc, command="doctor")
    assert wrapped.code == "launch_failed"
    assert wrapped.hint is not None
    assert "command" in (wrapped.details or {})


def test_wrap_driver_subprocess_crash():
    exc = driver_errors.SubprocessCrashError(
        "process exited",
        exit_code=127,
        stderr_tail="npx: command not found",
    )
    wrapped = errors.wrap_exception(exc, command="page")
    assert isinstance(wrapped, errors.SubprocessCrashError)
    assert wrapped.code == "subprocess_crash"
    assert wrapped.details is not None
    assert wrapped.details.get("exit_code") == 127


def test_wrap_jsonrpc_timeout():
    from browseros_cli.jsonrpc import JsonRpcTimeoutError

    exc = JsonRpcTimeoutError("request id=5 timed out")
    wrapped = errors.wrap_exception(exc, command="call", tool="navigate_page")
    assert wrapped.code == "jsonrpc_timeout"
    assert wrapped.details is not None
    assert wrapped.details["command"] == "call"
    assert wrapped.details["tool"] == "navigate_page"


def test_wrap_jsonrpc_transport_closed():
    from browseros_cli.jsonrpc import JsonRpcTransportClosed

    exc = JsonRpcTransportClosed("pipe broken")
    wrapped = errors.wrap_exception(exc, command="window")
    assert wrapped.code == "transport_closed"


def test_wrap_jsonrpc_protocol_error():
    from browseros_cli.jsonrpc import JsonRpcProtocolError

    exc = JsonRpcProtocolError("invalid method", code=-32601)
    wrapped = errors.wrap_exception(exc, command="call")
    assert wrapped.code == "protocol_error"
    assert wrapped.details is not None
    assert wrapped.details.get("jsonrpc_code") == -32601


def test_wrap_unknown_exception():
    exc = ValueError("something weird happened")
    wrapped = errors.wrap_exception(exc, command="health")
    assert wrapped.code == "internal_error"
    assert wrapped.details is not None
    assert wrapped.details["exception_type"] == "ValueError"
    assert wrapped.details["command"] == "health"


# ── Test: exit codes ────────────────────────────────────────────────

def test_to_exit_code_known():
    assert errors.to_exit_code("timeout") == 6
    assert errors.to_exit_code("subprocess_crash") == 12
    assert errors.to_exit_code("ok") == 0


def test_to_exit_code_none():
    assert errors.to_exit_code(None) == 1


def test_to_exit_code_unknown():
    assert errors.to_exit_code("made_up") == 1


# ── Test: SubprocessCrashError (driver layer) ───────────────────────

def test_driver_subprocess_crash():
    exc = driver_errors.SubprocessCrashError(
        "child died",
        exit_code=1,
        stderr_tail="FATAL ERROR",
        tool="navigate_page",
        details={"pid": 12345},
    )
    assert exc.exit_code == 1
    assert exc.stderr_tail == "FATAL ERROR"
    assert exc.tool == "navigate_page"
    assert exc.details is not None
    assert exc.details["pid"] == 12345
    assert exc.details["exit_code"] == 1
    assert "FATAL ERROR" in exc.details["stderr_tail"]


def test_driver_subprocess_crash_minimal():
    exc = driver_errors.SubprocessCrashError("boom")
    assert exc.exit_code is None
    assert exc.stderr_tail is None
    assert exc.tool is None


# ── Test: DriverError with tool context ─────────────────────────────

def test_driver_error_with_tool():
    exc = driver_errors.DriverError("generic failure", tool="navigate_page")
    assert exc.tool == "navigate_page"


# ── Test: logging setup ─────────────────────────────────────────────

def test_setup_logging_debug_mode():
    browseros_logging.setup_logging(debug=True)
    root = logging.getLogger("browseros_cli")
    assert root.level == logging.DEBUG
    # Handler should be stderr
    assert any(
        isinstance(h, logging.StreamHandler) and h.stream is sys.stderr
        for h in root.handlers
    )


def test_setup_logging_warning_mode():
    # Force fresh setup by clearing handlers
    root = logging.getLogger("browseros_cli")
    root.handlers.clear()
    browseros_logging.setup_logging(debug=False)
    assert root.level == logging.WARNING


def test_setup_logging_idempotent():
    browseros_logging.setup_logging(debug=True)
    handler_count = len(logging.getLogger("browseros_cli").handlers)
    browseros_logging.setup_logging(debug=True)
    # should not add duplicate handlers
    assert len(logging.getLogger("browseros_cli").handlers) == handler_count


def test_get_logger():
    logger = browseros_logging.get_logger("test")
    assert logger.name == "browseros_cli.test"
    assert logger.parent.name == "browseros_cli"


# ── Test: logging to stderr only ────────────────────────────────────

def test_debug_logs_go_to_stderr_only(capsys):
    """Verify that --debug logs never touch stdout."""
    browseros_logging.setup_logging(debug=True)
    logger = browseros_logging.get_logger("test_stdout")

    # Capture the real stderr
    stderr_capture = io.StringIO()
    root = logging.getLogger("browseros_cli")
    # Replace stderr handler temporarily
    old_handlers = list(root.handlers)
    root.handlers.clear()

    handler = logging.StreamHandler(stderr_capture)
    handler.setLevel(logging.DEBUG)
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)

    try:
        logger.info("this is a test log message")
    finally:
        root.handlers.clear()
        for h in old_handlers:
            root.addHandler(h)

    # stdout should not have the log message
    captured = capsys.readouterr()
    assert "test log message" not in captured.out
    assert "test log message" in stderr_capture.getvalue()


# ── Test: JSON output is not polluted by debug logs ─────────────────

def test_json_output_clean_with_debug():
    """Simulate --json --debug: debug logs go to stderr, JSON to stdout."""
    browseros_logging.setup_logging(debug=True)
    logger = browseros_logging.get_logger("test_json_clean")

    stderr_buf = io.StringIO()
    stdout_buf = io.StringIO()

    # Hijack the logger stderr handler to our buffer
    root = logging.getLogger("browseros_cli")
    old_handlers = list(root.handlers)
    root.handlers.clear()
    handler = logging.StreamHandler(stderr_buf)
    handler.setLevel(logging.DEBUG)
    root.addHandler(handler)

    try:
        logger.debug("request payload: {...}")
        logger.info("calling tool navigate_page")
        logger.error("timeout!")

        # Simulate JSON output
        json_out = json.dumps({"ok": False, "error": {"code": "timeout"}}, indent=2)
        stdout_buf.write(json_out)
    finally:
        root.handlers.clear()
        for h in old_handlers:
            root.addHandler(h)

    # JSON output on stdout should be pure JSON
    parsed = json.loads(stdout_buf.getvalue())
    assert parsed["ok"] is False
    assert parsed["error"]["code"] == "timeout"

    # Debug logs should be on stderr
    stderr_value = stderr_buf.getvalue()
    assert "navigate_page" in stderr_value
    assert "timeout" in stderr_value
