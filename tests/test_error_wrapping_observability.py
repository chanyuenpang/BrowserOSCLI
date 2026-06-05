from __future__ import annotations

import importlib
import sys
from pathlib import Path

# Ensure src/ is importable (conftest may not handle all cases)
_src = str(Path(__file__).resolve().parent.parent / "src")
if _src not in sys.path:
    sys.path.insert(0, _src)
    importlib.invalidate_caches()

from browseros_cli.driver_errors import SubprocessCrashError as DriverSubprocessCrashError
from browseros_cli.errors import category_for, wrap_exception
from browseros_cli.jsonrpc import JsonRpcProtocolError, JsonRpcTimeoutError


def test_wrap_success_path_no_exception_needed() -> None:
    # success path: nothing to wrap, but category mapping should stay stable for "ok"
    assert category_for("ok") is None


def test_wrap_jsonrpc_timeout_and_protocol() -> None:
    timeout_err = wrap_exception(JsonRpcTimeoutError("request timeout"), command="call", tool="tab.list")
    assert timeout_err.code == "jsonrpc_timeout"
    assert timeout_err.hint is not None
    assert timeout_err.details is not None
    assert timeout_err.details.get("command") == "call"

    proto_err = wrap_exception(JsonRpcProtocolError("bad payload", code=-32000), command="call", tool="tab.list")
    assert proto_err.code == "protocol_error"
    assert proto_err.hint is not None
    assert proto_err.details is not None
    assert proto_err.details.get("jsonrpc_code") == -32000


def test_wrap_subprocess_crash() -> None:
    exc = DriverSubprocessCrashError(
        "chrome mcp crashed",
        exit_code=137,
        stderr_tail="Killed",
        tool="driver",
    )
    wrapped = wrap_exception(exc, command="health", tool="driver")

    assert wrapped.code == "subprocess_crash"
    assert wrapped.hint is not None
    assert wrapped.details is not None
    assert wrapped.details.get("exit_code") == 137
    assert "stderr_tail" in wrapped.details
