"""Generic MCP streamable-http call layer for CLI."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from .errors import CLIError

_logger = logging.getLogger(__name__)

DEFAULT_ENDPOINT = "http://127.0.0.1:9201/mcp"
JSONRPC_VERSION = "2.0"
CLIENT_PROTOCOL_VERSION = "2024-11-05"
CLIENT_INFO = {
    "name": "browseros_cli",
    "version": "0.1.0",
}


class ConfigInvalidError(CLIError):
    code = "config_invalid"


class TimeoutError(CLIError):
    code = "timeout"


class NetworkError(CLIError):
    code = "network_error"


class ProtocolError(CLIError):
    code = "protocol_error"


class RemoteError(CLIError):
    code = "remote_error"


class ResponseInvalidError(CLIError):
    code = "response_invalid"


@dataclass(slots=True, frozen=True)
class MCPResult:
    tool: str
    result: Any
    raw: dict[str, Any]


def resolve_endpoint(endpoint: str | None) -> str:
    value = (endpoint or "").strip()
    return value or DEFAULT_ENDPOINT


def _validate_timeout(timeout: float) -> float:
    if timeout <= 0:
        raise ConfigInvalidError("Timeout must be greater than 0")
    return timeout


def _post_jsonrpc(
    *,
    endpoint: str,
    timeout: float,
    payload: dict[str, Any],
    expect_response: bool = True,
) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        endpoint,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw_text = response.read().decode("utf-8")
            _logger.debug("Response received: %s", raw_text[:300])
    except urllib.error.HTTPError as exc:
        _logger.error("MCP endpoint returned HTTP %d", exc.code)
        raise ProtocolError(f"MCP endpoint returned HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", None)
        if isinstance(reason, TimeoutError) or "timed out" in str(reason).lower():
            _logger.error("Request to %s timed out", endpoint)
            raise TimeoutError("Request timed out") from exc
        _logger.error("Unable to reach MCP endpoint %s: %s", endpoint, reason or exc)
        raise NetworkError(f"Unable to reach MCP endpoint: {reason or exc}") from exc
    except TimeoutError:
        _logger.error("Request to %s timed out", endpoint)
        raise
    except Exception as exc:
        if "timed out" in str(exc).lower():
            _logger.error("Request to %s timed out: %s", endpoint, exc)
            raise TimeoutError("Request timed out") from exc
        _logger.error("Network request failed: %s", exc)
        raise NetworkError(f"Network request failed: {exc}") from exc

    if not expect_response and not raw_text.strip():
        return {}

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        _logger.error("MCP response is not valid JSON: %s", raw_text[:200])
        raise ProtocolError("MCP response is not valid JSON") from exc

    if not expect_response and data is None:
        return {}

    if not isinstance(data, dict):
        _logger.error("MCP response is not a JSON object: type=%s", type(data).__name__)
        raise ResponseInvalidError("MCP response must be a JSON object")

    if data.get("jsonrpc") != JSONRPC_VERSION:
        _logger.error("Invalid JSON-RPC version: %s", data.get("jsonrpc"))
        raise ProtocolError("Invalid JSON-RPC version in response")

    return data


def _initialize_session(*, endpoint: str, timeout: float) -> None:
    payload = {
        "jsonrpc": JSONRPC_VERSION,
        "id": "browseros-cli-init-1",
        "method": "initialize",
        "params": {
            "protocolVersion": CLIENT_PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": CLIENT_INFO,
        },
    }
    data = _post_jsonrpc(endpoint=endpoint, timeout=timeout, payload=payload)
    if "error" in data and data["error"] is not None:
        error = data["error"]
        if isinstance(error, dict):
            message = str(error.get("message") or "MCP initialize failed")
            code = error.get("code")
            _logger.error("MCP initialize error: %s (code=%s)", message, code)
            raise RemoteError(f"{message} (code={code})")
        raise RemoteError("MCP initialize failed")

    notification_payload = {
        "jsonrpc": JSONRPC_VERSION,
        "method": "notifications/initialized",
        "params": {},
    }
    _post_jsonrpc(
        endpoint=endpoint,
        timeout=timeout,
        payload=notification_payload,
        expect_response=False,
    )



def list_tools(*, endpoint: str | None, timeout: float) -> dict[str, Any]:
    endpoint_value = resolve_endpoint(endpoint)
    timeout_value = _validate_timeout(timeout)
    payload = {
        "jsonrpc": JSONRPC_VERSION,
        "id": "browseros-cli-tools-list-1",
        "method": "tools/list",
        "params": {},
    }

    _logger.info("Listing MCP tools via %s (timeout=%.1fs)", endpoint_value, timeout_value)
    _logger.debug("Request payload: %s", json.dumps(payload, ensure_ascii=False)[:300])

    _initialize_session(endpoint=endpoint_value, timeout=timeout_value)
    data = _post_jsonrpc(endpoint=endpoint_value, timeout=timeout_value, payload=payload)

    if "error" in data and data["error"] is not None:
        error = data["error"]
        if isinstance(error, dict):
            message = str(error.get("message") or "Remote MCP tools/list failed")
            code = error.get("code")
            _logger.error("Remote MCP error: %s (code=%s)", message, code)
            raise RemoteError(f"{message} (code={code})")
        _logger.error("Remote MCP tools/list failed")
        raise RemoteError("Remote MCP tools/list failed")

    if "result" not in data:
        _logger.error("MCP response missing 'result' key")
        raise ResponseInvalidError("MCP response missing 'result'")

    _logger.info("MCP tools listed successfully")
    return data["result"]


def call_tool(*, endpoint: str | None, timeout: float, tool: str, args: dict[str, Any] | None = None) -> MCPResult:
    if not tool or not tool.strip():
        raise ConfigInvalidError("Target tool is required")

    endpoint_value = resolve_endpoint(endpoint)
    timeout_value = _validate_timeout(timeout)
    payload = {
        "jsonrpc": JSONRPC_VERSION,
        "id": "browseros-cli-1",
        "method": "tools/call",
        "params": {
            "name": tool,
            "arguments": args or {},
        },
    }

    _logger.info("Calling MCP tool '%s' via %s (timeout=%.1fs)", tool, endpoint_value, timeout_value)
    _logger.debug("Request payload: %s", json.dumps(payload, ensure_ascii=False)[:300])

    _initialize_session(endpoint=endpoint_value, timeout=timeout_value)
    data = _post_jsonrpc(endpoint=endpoint_value, timeout=timeout_value, payload=payload)

    if "error" in data and data["error"] is not None:
        error = data["error"]
        if isinstance(error, dict):
            message = str(error.get("message") or "Remote MCP tool call failed")
            code = error.get("code")
            _logger.error("Remote MCP error: %s (code=%s)", message, code)
            raise RemoteError(f"{message} (code={code})")
        _logger.error("Remote MCP tool call failed")
        raise RemoteError("Remote MCP tool call failed")

    if "result" not in data:
        _logger.error("MCP response missing 'result' key")
        raise ResponseInvalidError("MCP response missing 'result'")

    _logger.info("MCP tool '%s' completed successfully", tool)
    return MCPResult(tool=tool, result=data["result"], raw=data)
