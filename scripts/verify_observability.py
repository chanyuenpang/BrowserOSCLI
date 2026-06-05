#!/usr/bin/env python3
"""Verification script for error wrapping, logging, and observability.

Covers three scenarios:
  1. Success path — normal output, no debug noise on stdout
  2. Protocol error — JSONRPC error / timeout → readable wrapped error
  3. Subprocess crash — SubprocessCrashError → diagnostic output

Usage:
  python scripts/verify_observability.py          # normal output
  BROWSEROS_DEBUG=1 python scripts/verify_observability.py  # with debug logs
"""

from __future__ import annotations

import io
import json
import logging
import os
import subprocess
import sys
import traceback
from pathlib import Path

# Allow importing from src
_src = Path(__file__).resolve().parent.parent / "src"
if str(_src) not in sys.path:
    sys.path.insert(0, str(_src))

from browseros_cli.errors import (
    CLIError,
    ERROR_HINTS,
    ErrorPayload,
    SubprocessCrashError,
    category_for,
    resolve_hint,
    to_exit_code,
    wrap_exception,
)
from browseros_cli.logging import setup_logging, get_logger

# ── Helpers ──────────────────────────────────────────────────────────

GREEN = "\033[92m"
RED = "\033[91m"
BLUE = "\033[94m"
YELLOW = "\033[93m"
RESET = "\033[0m"

_passed = 0
_failed = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global _passed, _failed
    if condition:
        _passed += 1
        print(f"  {GREEN}✓{RESET} {name}")
    else:
        _failed += 1
        print(f"  {RED}✗{RESET} {name}")
        if detail:
            print(f"    {RED}{detail}{RESET}")


def section(title: str) -> None:
    print(f"\n{BLUE}── {title} ──{RESET}")


def banner(text: str) -> None:
    print(f"\n{YELLOW}{'='*60}{RESET}")
    print(f"{YELLOW}  {text}{RESET}")
    print(f"{YELLOW}{'='*60}{RESET}")


# ── Capture debug log output ──────────────────────────────────────

def capture_debug_logs() -> io.StringIO:
    """Redirect stderr to capture debug logs for verification."""
    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger("browseros_cli")
    root.setLevel(logging.DEBUG)
    root.handlers.clear()
    root.addHandler(handler)
    return buf


# ═════════════════════════════════════════════════════════════════════
# Scenario 1: Success
# ═════════════════════════════════════════════════════════════════════


def test_error_payload_serialization() -> None:
    """Success: ErrorPayload.to_dict() and JSON serialization work."""
    section("Scenario 1a — ErrorPayload serialization (success path)")

    payload = ErrorPayload(
        code="ok",
        message="Command completed",
        category=None,
        tool="ping",
        hint=None,
    )
    d = payload.to_dict()
    check("has 'code'", d["code"] == "ok")
    check("has 'message'", d["message"] == "Command completed")
    check("has 'tool'", d["tool"] == "ping")
    check("category absent", "category" not in d)

    # JSON round-trip
    raw = json.dumps(d)
    parsed = json.loads(raw)
    check("JSON round-trip", parsed["code"] == "ok")


def test_success_does_not_trigger_error_log() -> None:
    """Success: wrap_exception on CLIError passes through silently."""
    section("Scenario 1b — wrap_exception passthrough (success path)")

    buf = capture_debug_logs()

    original = CLIError("all good", code="ok")
    result = wrap_exception(original, command="health")

    # Assert identity
    check("returns same object", result is original)
    check("code preserved", result.code == "ok")

    # Debug log should be present (passthrough logged at DEBUG)
    log_text = buf.getvalue()
    check("logs passthrough at DEBUG", "already CLIError" in log_text)
    check("logs contain code", "code=ok" in log_text)


# ═════════════════════════════════════════════════════════════════════
# Scenario 2: Protocol errors
# ═════════════════════════════════════════════════════════════════════


def test_jsonrpc_timeout_wrapping() -> None:
    """Protocol: JsonRpcTimeoutError → CLIError with jsonrpc_timeout code."""
    section("Scenario 2a — JSON-RPC timeout wrapping")

    from browseros_cli.jsonrpc import JsonRpcTimeoutError

    buf = capture_debug_logs()

    exc = JsonRpcTimeoutError("request timed out after 5s")
    wrapped = wrap_exception(exc, command="call", tool="navigate")

    check("wraps to CLIError", isinstance(wrapped, CLIError))
    check("code is jsonrpc_timeout", wrapped.code == "jsonrpc_timeout")
    check("has hint", wrapped.hint == ERROR_HINTS["jsonrpc_timeout"])
    check("category is timeout", category_for(wrapped.code) == "timeout")
    check("exit code 6", to_exit_code(wrapped.code) == 6)
    check("details has command", wrapped.details is not None and wrapped.details.get("command") == "call")
    check("details has tool", wrapped.details is not None and wrapped.details.get("tool") == "navigate")

    log_text = buf.getvalue()
    check("logs wrapping at DEBUG", "wrapping JsonRpcTimeoutError" in log_text)
    check("logs target code", "jsonrpc_timeout" in log_text)


def test_jsonrpc_protocol_error_wrapping() -> None:
    """Protocol: JsonRpcProtocolError → CLIError with protocol_error code."""
    section("Scenario 2b — JSON-RPC protocol error wrapping")

    from browseros_cli.jsonrpc import JsonRpcProtocolError

    buf = capture_debug_logs()

    exc = JsonRpcProtocolError("invalid jsonrpc version", code=-32600)
    wrapped = wrap_exception(exc, command="call", tool="screenshot")

    check("wraps to CLIError", isinstance(wrapped, CLIError))
    check("code is protocol_error", wrapped.code == "protocol_error")
    check("category is protocol", category_for(wrapped.code) == "protocol")
    check("has hint", wrapped.hint == ERROR_HINTS["protocol_error"])
    check("details has jsonrpc_code", wrapped.details is not None and wrapped.details.get("jsonrpc_code") == -32600)

    log_text = buf.getvalue()
    check("logs wrapping at DEBUG", "wrapping JsonRpcProtocolError" in log_text)


def test_transport_closed_wrapping() -> None:
    """Protocol: JsonRpcTransportClosed → CLIError with transport_closed code."""
    section("Scenario 2c — Transport closed wrapping")

    from browseros_cli.jsonrpc import JsonRpcTransportClosed

    buf = capture_debug_logs()

    exc = JsonRpcTransportClosed("connection reset by peer")
    wrapped = wrap_exception(exc, command="page")

    check("wraps to CLIError", isinstance(wrapped, CLIError))
    check("code is transport_closed", wrapped.code == "transport_closed")
    check("category is transport", category_for(wrapped.code) == "transport")
    check("has hint", wrapped.hint == ERROR_HINTS["transport_closed"])
    check("exit code 16", to_exit_code(wrapped.code) == 16)

    log_text = buf.getvalue()
    check("logs wrapping at DEBUG", "wrapping JsonRpcTransportClosed" in log_text)


def test_mcp_remote_error_wrapping() -> None:
    """Protocol: RemoteError → CLIError pass-through."""
    section("Scenario 2d — MCP remote error (already CLIError)")

    from browseros_cli.mcp_call import RemoteError

    buf = capture_debug_logs()

    exc = RemoteError("tool not found (code=-32601)")
    wrapped = wrap_exception(exc, command="call", tool="nonexistent")

    check("returns same object", wrapped is exc)
    check("code is remote_error", wrapped.code == "remote_error")
    check("category is remote", category_for(wrapped.code) == "remote")

    log_text = buf.getvalue()
    check("logs passthrough at DEBUG", "already CLIError" in log_text)


# ═════════════════════════════════════════════════════════════════════
# Scenario 3: Subprocess crash
# ═════════════════════════════════════════════════════════════════════


def test_subprocess_crash_from_driver_error() -> None:
    """Subprocess: driver SubprocessCrashError → CLI SubprocessCrashError."""
    section("Scenario 3a — Driver SubprocessCrashError wrapping")

    from browseros_cli.driver_errors import SubprocessCrashError as DriverSCE

    buf = capture_debug_logs()

    exc = DriverSCE(
        "chrome-devtools-mcp exited with code 137",
        exit_code=137,
        stderr_tail="Killed\nmemory exhausted\n",
        tool="navigate",
    )
    wrapped = wrap_exception(exc, command="call", tool="navigate")

    check("wraps to CLI SubprocessCrashError", isinstance(wrapped, SubprocessCrashError))
    check("code is subprocess_crash", wrapped.code == "subprocess_crash")
    check("category is subprocess", category_for(wrapped.code) == "subprocess")
    check("has hint about MCP server", "chrome-devtools-mcp" in (wrapped.hint or ""))
    check("exit code 12", to_exit_code(wrapped.code) == 12)
    check("details has exit_code", wrapped.details is not None and wrapped.details.get("exit_code") == 137)
    check("details has stderr_tail", wrapped.details is not None and "stderr_tail" in wrapped.details)

    log_text = buf.getvalue()
    check("logs wrapping at DEBUG", "wrapping driver SubprocessCrashError" in log_text)
    check("logs exit_code", "exit_code=137" in log_text)


def test_subprocess_crash_from_cli_direct() -> None:
    """Subprocess: CLI SubprocessCrashError direct usage."""
    section("Scenario 3b — CLI SubprocessCrashError direct construction")

    exc = SubprocessCrashError(
        "backend process crashed",
        exit_code=1,
        stderr_tail="Error: Cannot find module 'chrome-devtools-mcp'\n",
    )

    check("is CLIError", isinstance(exc, CLIError))
    check("code is subprocess_crash", exc.code == "subprocess_crash")
    check("has exit_code", exc.details is not None and exc.details.get("exit_code") == 1)
    check("stderr_tail truncated", exc.details is not None and len(exc.details.get("stderr_tail", "")) <= 500)

    # Verify it appears correctly in ErrorPayload
    payload = ErrorPayload(
        code=exc.code,
        message=exc.message,
        category=category_for(exc.code),
        hint=exc.hint,
        details=exc.details,
    )
    d = payload.to_dict()
    check("payload has category", d["category"] == "subprocess")
    check("payload has details", "details" in d and "exit_code" in d["details"])


def test_launch_failed_wrapping() -> None:
    """Driver: LaunchFailedError → CLIError with launch_failed code."""
    section("Scenario 3c — LaunchFailedError wrapping")

    from browseros_cli.driver_errors import LaunchFailedError

    buf = capture_debug_logs()

    exc = LaunchFailedError("command not found: npx")
    wrapped = wrap_exception(exc, command="health")

    check("wraps to CLIError", isinstance(wrapped, CLIError))
    check("code is launch_failed", wrapped.code == "launch_failed")
    check("category is driver", category_for(wrapped.code) == "driver")
    check("has hint about npx", "npx" in (wrapped.hint or ""))
    check("exit code 13", to_exit_code(wrapped.code) == 13)

    log_text = buf.getvalue()
    check("logs wrapping at DEBUG", "wrapping driver LaunchFailedError" in log_text)


# ═════════════════════════════════════════════════════════════════════
# Observability: debug output isolation
# ═════════════════════════════════════════════════════════════════════


def test_debug_logs_isolated_from_stdout() -> None:
    """Verify debug logs only go to stderr, never stdout."""
    section("Observability — debug logs isolated to stderr")

    test_script = """
import sys
sys.path.insert(0, "{src}")
from browseros_cli.errors import wrap_exception, CLIError
from browseros_cli.logging import setup_logging

setup_logging(debug=True)

# Trigger wrapping to produce debug logs
exc = RuntimeError("test boom")
wrapped = wrap_exception(exc, command="test")
print("STDOUT_OK")
""".format(src=str(_src.resolve()))

    result = subprocess.run(
        [sys.executable, "-c", test_script],
        capture_output=True,
        text=True,
        timeout=10,
    )

    check("stdout clean", "STDOUT_OK" in result.stdout)
    check("no debug on stdout", "DEBUG" not in result.stdout, result.stdout)
    check("debug on stderr", "DEBUG" in result.stderr or "internal_error" in result.stderr.lower(),
          f"stderr={result.stderr[:200]}" if result.stderr else "stderr empty")


def test_normal_mode_no_debug_on_stderr() -> None:
    """Without debug, stderr should be clean (WARNING+ only)."""
    section("Observability — normal mode no debug noise")

    test_script = """
import sys
sys.path.insert(0, "{src}")
from browseros_cli.errors import wrap_exception
from browseros_cli.logging import setup_logging

setup_logging(debug=False)

exc = RuntimeError("test boom")
wrapped = wrap_exception(exc, command="test")
print("NORMAL_OK")
""".format(src=str(_src.resolve()))

    result = subprocess.run(
        [sys.executable, "-c", test_script],
        capture_output=True,
        text=True,
        timeout=10,
    )

    check("stdout clean", "NORMAL_OK" in result.stdout)
    check("stderr clean (no DEBUG)", "DEBUG" not in result.stderr,
          f"stderr={result.stderr[:200]}")


# ═════════════════════════════════════════════════════════════════════
# Edge cases
# ═════════════════════════════════════════════════════════════════════


def test_unknown_exception_wrapping() -> None:
    """Edge case: plain RuntimeError → internal_error."""
    section("Edge — Unknown exception → internal_error")

    buf = capture_debug_logs()

    exc = RuntimeError("something weird happened")
    wrapped = wrap_exception(exc, command="doctor")

    check("wraps to CLIError", isinstance(wrapped, CLIError))
    check("code is internal_error", wrapped.code == "internal_error")
    check("category is internal", category_for(wrapped.code) == "internal")
    check("has hint", wrapped.hint == ERROR_HINTS["internal_error"])
    check("details has exception_type", wrapped.details is not None and wrapped.details.get("exception_type") == "RuntimeError")

    log_text = buf.getvalue()
    check("logs wrapping at DEBUG", "wrapping unknown RuntimeError" in log_text)


def test_to_exit_code_fallbacks() -> None:
    """Edge: to_exit_code for unknown codes."""
    section("Edge — exit code fallbacks")

    check("known code", to_exit_code("validation_error") == 2)
    check("unknown code → 1", to_exit_code("nonexistent_code") == 1)
    check("None → 1", to_exit_code(None) == 1)
    check("empty → 1", to_exit_code("") == 1)


def test_resolve_hint_coverage() -> None:
    """Edge: resolve_hint for all expected codes."""
    section("Edge — hint coverage")

    expected_codes = [
        "timeout", "network_error", "protocol_error", "remote_error",
        "response_invalid", "subprocess_crash", "launch_failed",
        "session_create_error", "not_ready", "transport_closed",
        "jsonrpc_timeout", "validation_error", "config_invalid",
        "internal_error", "command_not_found",
    ]
    for code in expected_codes:
        hint = resolve_hint(code)
        check(f"hint for {code}", hint is not None and len(hint) > 5,
              detail=f"got: {hint}")


def test_category_for_all_codes() -> None:
    """Edge: category_for returns correct categories."""
    section("Edge — category mapping")

    checks = [
        ("timeout", "timeout"),
        ("jsonrpc_timeout", "timeout"),
        ("network_error", "network"),
        ("protocol_error", "protocol"),
        ("remote_error", "remote"),
        ("subprocess_crash", "subprocess"),
        ("launch_failed", "driver"),
        ("transport_closed", "transport"),
        ("validation_error", "validation"),
        ("config_invalid", "config"),
        ("internal_error", "internal"),
        ("unknown_code", None),
    ]
    for code, expected_cat in checks:
        cat = category_for(code)
        check(f"category_for({code}) = {expected_cat}", cat == expected_cat,
              detail=f"got: {cat}")


# ═════════════════════════════════════════════════════════════════════
# Main
# ═════════════════════════════════════════════════════════════════════


def main() -> int:
    global _passed, _failed
    banner("BrowserOSCLI Observability Verification")

    test_error_payload_serialization()
    test_success_does_not_trigger_error_log()

    test_jsonrpc_timeout_wrapping()
    test_jsonrpc_protocol_error_wrapping()
    test_transport_closed_wrapping()
    test_mcp_remote_error_wrapping()

    test_subprocess_crash_from_driver_error()
    test_subprocess_crash_from_cli_direct()
    test_launch_failed_wrapping()

    test_debug_logs_isolated_from_stdout()
    test_normal_mode_no_debug_on_stderr()

    test_unknown_exception_wrapping()
    test_to_exit_code_fallbacks()
    test_resolve_hint_coverage()
    test_category_for_all_codes()

    print(f"\n{GREEN if _failed == 0 else RED}"
          f"{'='*60}{RESET}")
    print(f"  {_passed} passed, {_failed} failed, {_passed + _failed} total")
    print(f"{GREEN if _failed == 0 else RED}{'='*60}{RESET}")

    return 0 if _failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
