"""Integration tests for JSON-RPC stdio transport.

Uses the mock JSON-RPC server (tests/mock_server.py) to verify:
- Request/response round-trip
- Error response handling
- Timeout handling
- Notification sending
- Connect/disconnect lifecycle
- jsonrpc.py message parsing (standalone unit tests)
"""

from __future__ import annotations

import sys
import threading
import time as _time
from pathlib import Path

# Ensure the package is importable from src/ (not the root shim)
_src = Path(__file__).resolve().parent.parent / "src"
_src_str = str(_src)
_sys_path_clean = [p for p in sys.path if p not in ("", ".")]
sys.path.clear()
sys.path.append(_src_str)
sys.path.extend(_sys_path_clean)
import importlib
importlib.invalidate_caches()

from browseros_cli.jsonrpc import (
    JSONRPC_VERSION,
    PARSE_ERROR,
    INVALID_REQUEST,
    JsonRpcErrorPayload,
    JsonRpcNotification,
    JsonRpcProtocolError,
    JsonRpcRequest,
    JsonRpcResponse,
    JsonRpcTimeoutError,
    JsonRpcTransportClosed,
    parse_message,
)
from browseros_cli.stdio_transport import StdioTransport

_MOCK_SERVER = Path(__file__).resolve().parent / "mock_server.py"


# ── Helpers ─────────────────────────────────────────────────────────


def _make_ping_payload(transport: StdioTransport) -> dict:
    return {
        "jsonrpc": JSONRPC_VERSION,
        "method": "ping",
        "id": transport.next_id(),
    }


# ── jsonrpc.py unit tests ───────────────────────────────────────────


def test_parse_valid_request() -> None:
    raw = '{"jsonrpc":"2.0","method":"ping","id":1,"params":{}}'
    msg = parse_message(raw)
    assert isinstance(msg, JsonRpcRequest)
    assert msg.method == "ping"
    assert msg.id == 1


def test_parse_valid_response() -> None:
    raw = '{"jsonrpc":"2.0","id":1,"result":"pong"}'
    msg = parse_message(raw)
    assert isinstance(msg, JsonRpcResponse)
    assert msg.id == 1
    assert msg.result == "pong"


def test_parse_error_response() -> None:
    raw = '{"jsonrpc":"2.0","id":1,"error":{"code":-32000,"message":"boom"}}'
    msg = parse_message(raw)
    assert isinstance(msg, JsonRpcResponse)
    assert msg.is_error
    assert msg.error is not None
    assert msg.error.code == -32000
    assert msg.error.message == "boom"


def test_parse_notification() -> None:
    raw = '{"jsonrpc":"2.0","method":"initialized","params":{}}'
    msg = parse_message(raw)
    assert isinstance(msg, JsonRpcNotification)
    assert msg.method == "initialized"


def test_parse_invalid_json() -> None:
    try:
        parse_message("not json")
        assert False, "Should raise"
    except JsonRpcProtocolError as e:
        assert e.code == PARSE_ERROR


def test_parse_missing_method() -> None:
    try:
        parse_message('{"jsonrpc":"2.0","id":1}')
        assert False, "Should raise"
    except JsonRpcProtocolError as e:
        assert e.code == INVALID_REQUEST


def test_parse_wrong_version() -> None:
    try:
        parse_message('{"jsonrpc":"1.0","method":"ping"}')
        assert False, "Should raise"
    except JsonRpcProtocolError as e:
        assert e.code == INVALID_REQUEST


def test_jsonrpc_request_to_dict() -> None:
    req = JsonRpcRequest(method="ping", params={"a": 1}, id=42)
    d = req.to_dict()
    assert d["jsonrpc"] == "2.0"
    assert d["method"] == "ping"
    assert d["params"] == {"a": 1}
    assert d["id"] == 42


def test_jsonrpc_response_from_dict() -> None:
    resp = JsonRpcResponse.from_dict({
        "jsonrpc": "2.0",
        "id": 10,
        "result": "ok",
    })
    assert resp.id == 10
    assert resp.result == "ok"
    assert resp.error is None
    assert not resp.is_error


def test_error_payload_roundtrip() -> None:
    err = JsonRpcErrorPayload(code=-32000, message="boom", data={"extra": True})
    d = err.to_dict()
    parsed = JsonRpcErrorPayload.from_dict(d)
    assert parsed.code == -32000
    assert parsed.message == "boom"
    assert parsed.data == {"extra": True}


# ── Transport integration tests ─────────────────────────────────────


def test_connect_disconnect() -> None:
    t = StdioTransport(
        command=[sys.executable, str(_MOCK_SERVER)],
        default_timeout=5.0,
    )
    assert not t.is_connected()
    t.connect()
    assert t.is_connected()
    t.disconnect()
    assert not t.is_connected()


def test_ping_pong() -> None:
    t = StdioTransport(
        command=[sys.executable, str(_MOCK_SERVER)],
        default_timeout=5.0,
    )
    t.connect()
    try:
        result = t.send({"method": "ping", "id": t.next_id()})
        assert result == "pong", f"Expected 'pong', got {result!r}"
    finally:
        t.disconnect()


def test_echo() -> None:
    t = StdioTransport(
        command=[sys.executable, str(_MOCK_SERVER)],
        default_timeout=5.0,
    )
    t.connect()
    try:
        result = t.send({
            "method": "echo",
            "id": t.next_id(),
            "params": {"hello": "world", "num": 42},
        })
        assert result == {"hello": "world", "num": 42}, f"Echo mismatch: {result}"
    finally:
        t.disconnect()


def test_error_response() -> None:
    t = StdioTransport(
        command=[sys.executable, str(_MOCK_SERVER)],
        default_timeout=5.0,
    )
    t.connect()
    try:
        t.send({"method": "error_test", "id": t.next_id()})
        assert False, "Should raise JsonRpcProtocolError"
    except JsonRpcProtocolError as e:
        assert e.code == -32000
        assert "Intentional test error" in str(e)
    finally:
        t.disconnect()


def test_method_not_found() -> None:
    t = StdioTransport(
        command=[sys.executable, str(_MOCK_SERVER)],
        default_timeout=5.0,
    )
    t.connect()
    try:
        t.send({"method": "nonexistent", "id": t.next_id()})
        assert False, "Should raise"
    except JsonRpcProtocolError:
        pass  # expected
    finally:
        t.disconnect()


def test_timeout() -> None:
    t = StdioTransport(
        command=[sys.executable, str(_MOCK_SERVER)],
        default_timeout=5.0,
    )
    t.connect()
    try:
        t.send(
            {"method": "slow", "id": t.next_id()},
            timeout=0.5,
        )
        assert False, "Should raise timeout"
    except JsonRpcTimeoutError:
        pass  # expected
    finally:
        t.disconnect()


def test_send_notification() -> None:
    t = StdioTransport(
        command=[sys.executable, str(_MOCK_SERVER)],
        default_timeout=5.0,
    )
    t.connect()
    try:
        # Notification — no response expected, should not block
        t.send_notification({
            "jsonrpc": JSONRPC_VERSION,
            "method": "notifications/initialized",
            "params": {},
        })
        # Also verify normal request works after notification
        result = t.send({"method": "ping", "id": t.next_id()})
        assert result == "pong"
    finally:
        t.disconnect()


def test_multiple_sequential_requests() -> None:
    t = StdioTransport(
        command=[sys.executable, str(_MOCK_SERVER)],
        default_timeout=5.0,
    )
    t.connect()
    try:
        for i in range(10):
            result = t.send({"method": "ping", "id": t.next_id()})
            assert result == "pong", f"Round {i} failed: {result}"
    finally:
        t.disconnect()


def test_connect_twice() -> None:
    t = StdioTransport(
        command=[sys.executable, str(_MOCK_SERVER)],
        default_timeout=5.0,
    )
    t.connect()
    try:
        # Second connect should be a no-op
        t.connect()
    finally:
        t.disconnect()


def test_send_without_connect() -> None:
    t = StdioTransport(
        command=[sys.executable, str(_MOCK_SERVER)],
    )
    try:
        t.send({"method": "ping", "id": 1})
        assert False, "Should raise RuntimeError"
    except RuntimeError as e:
        assert "not connected" in str(e).lower()


def test_command_not_found() -> None:
    t = StdioTransport(command=["/nonexistent/binary_xyz_42"])
    try:
        t.connect()
        assert False, "Should raise RuntimeError"
    except RuntimeError:
        pass


def test_auto_jsonrpc_version() -> None:
    """send() should inject jsonrpc field if missing."""
    t = StdioTransport(
        command=[sys.executable, str(_MOCK_SERVER)],
        default_timeout=5.0,
    )
    t.connect()
    try:
        result = t.send({"method": "ping", "id": t.next_id()})
        assert result == "pong"
    finally:
        t.disconnect()


def test_auto_id_generation() -> None:
    """send() should auto-generate id if payload has none."""
    t = StdioTransport(
        command=[sys.executable, str(_MOCK_SERVER)],
        default_timeout=5.0,
    )
    t.connect()
    try:
        result = t.send({"method": "ping"})
        assert result == "pong"
    finally:
        t.disconnect()


# ── Runner ───────────────────────────────────────────────────────────


def run_tests() -> int:
    tests = [
        # Unit tests (jsonrpc.py)
        ("test_parse_valid_request", test_parse_valid_request),
        ("test_parse_valid_response", test_parse_valid_response),
        ("test_parse_error_response", test_parse_error_response),
        ("test_parse_notification", test_parse_notification),
        ("test_parse_invalid_json", test_parse_invalid_json),
        ("test_parse_missing_method", test_parse_missing_method),
        ("test_parse_wrong_version", test_parse_wrong_version),
        ("test_jsonrpc_request_to_dict", test_jsonrpc_request_to_dict),
        ("test_jsonrpc_response_from_dict", test_jsonrpc_response_from_dict),
        ("test_error_payload_roundtrip", test_error_payload_roundtrip),
        # Integration tests
        ("test_connect_disconnect", test_connect_disconnect),
        ("test_ping_pong", test_ping_pong),
        ("test_echo", test_echo),
        ("test_error_response", test_error_response),
        ("test_method_not_found", test_method_not_found),
        ("test_timeout", test_timeout),
        ("test_send_notification", test_send_notification),
        ("test_multiple_sequential_requests", test_multiple_sequential_requests),
        ("test_connect_twice", test_connect_twice),
        ("test_send_without_connect", test_send_without_connect),
        ("test_command_not_found", test_command_not_found),
        ("test_auto_jsonrpc_version", test_auto_jsonrpc_version),
        ("test_auto_id_generation", test_auto_id_generation),
    ]

    passed = 0
    failed = 0
    errors: list[str] = []

    for name, func in tests:
        print(f"  [{name}] ...", end=" ", flush=True)
        try:
            func()
            print("PASS")
            passed += 1
        except AssertionError as e:
            print(f"FAIL: {e}")
            failed += 1
            errors.append(f"{name}: {e}")
        except Exception as e:
            print(f"ERROR: {e.__class__.__name__}: {e}")
            failed += 1
            errors.append(f"{name}: {e.__class__.__name__}: {e}")

    print(f"\n── Results: {passed} passed, {failed} failed, {passed+failed} total ──")
    if errors:
        print("\nFailures:")
        for err in errors:
            print(f"  - {err}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(run_tests())
