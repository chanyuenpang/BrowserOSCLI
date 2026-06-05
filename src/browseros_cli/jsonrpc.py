"""JSON-RPC 2.0 data structures, constants, and message parsing.

This module is transport-agnostic: it defines the JSON-RPC message types
and helpers used by any transport layer (stdio, HTTP, WebSocket, etc).
"""

from __future__ import annotations

import json as _json
from dataclasses import dataclass, field
from typing import Any

JSONRPC_VERSION = "2.0"

# ── Standard JSON-RPC error codes ──────────────────────────────────────
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

# Custom error codes (server-defined range: -32000 to -32099)
SERVER_ERROR_START = -32000
SERVER_ERROR_END = -32099
TRANSPORT_CLOSED = -32001
TIMEOUT_ERROR = -32002


# ── Exception types ────────────────────────────────────────────────────

class JsonRpcProtocolError(Exception):
    """Raised when a received message violates the JSON-RPC spec."""

    def __init__(self, message: str, *, code: int = INVALID_REQUEST) -> None:
        super().__init__(message)
        self.code = code


class JsonRpcTimeoutError(Exception):
    """Raised when a pending request times out."""


class JsonRpcTransportClosed(Exception):
    """Raised when the transport is closed while a request is pending."""


# ── Data structures ────────────────────────────────────────────────────


@dataclass(slots=True)
class JsonRpcErrorPayload:
    """A JSON-RPC error object (appears inside a response)."""

    code: int
    message: str
    data: Any = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.data is not None:
            d["data"] = self.data
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "JsonRpcErrorPayload":
        return cls(
            code=int(d.get("code", INTERNAL_ERROR)),
            message=str(d.get("message", "Unknown error")),
            data=d.get("data"),
        )


@dataclass(slots=True)
class JsonRpcRequest:
    """An outgoing JSON-RPC 2.0 request."""

    method: str
    params: dict[str, Any] | None = None
    id: int | str | None = None
    jsonrpc: str = field(default=JSONRPC_VERSION, init=False)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "jsonrpc": self.jsonrpc,
            "method": self.method,
        }
        if self.id is not None:
            d["id"] = self.id
        if self.params is not None:
            d["params"] = self.params
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "JsonRpcRequest":
        id_val = d.get("id")
        # "id" may be absent for notifications
        return cls(
            method=str(d["method"]),
            params=d.get("params"),
            id=id_val,
        )


@dataclass(slots=True)
class JsonRpcResponse:
    """A received JSON-RPC 2.0 response (success or error)."""

    id: int | str | None
    result: Any = None
    error: JsonRpcErrorPayload | None = None
    jsonrpc: str = field(default=JSONRPC_VERSION, init=False)

    @property
    def is_error(self) -> bool:
        return self.error is not None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "JsonRpcResponse":
        error_dict = d.get("error")
        return cls(
            id=d.get("id"),
            result=d.get("result"),
            error=JsonRpcErrorPayload.from_dict(error_dict) if error_dict else None,
        )

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "jsonrpc": self.jsonrpc,
        }
        if self.id is not None:
            d["id"] = self.id
        if self.error is not None:
            d["error"] = self.error.to_dict()
        else:
            d["result"] = self.result
        return d


@dataclass(slots=True)
class JsonRpcNotification:
    """A JSON-RPC 2.0 notification (no id field)."""

    method: str
    params: dict[str, Any] | None = None
    jsonrpc: str = field(default=JSONRPC_VERSION, init=False)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "jsonrpc": self.jsonrpc,
            "method": self.method,
        }
        if self.params is not None:
            d["params"] = self.params
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "JsonRpcNotification":
        return cls(
            method=str(d["method"]),
            params=d.get("params"),
        )


# ── Message parsing ────────────────────────────────────────────────────


def parse_message(raw: str) -> JsonRpcRequest | JsonRpcResponse | JsonRpcNotification:
    """Parse a raw JSON string into a JSON-RPC message object.

    Returns the appropriate typed message.  Raises JsonRpcProtocolError
    on malformed JSON or structurally invalid messages.
    """
    try:
        data = _json.loads(raw)
    except _json.JSONDecodeError as exc:
        raise JsonRpcProtocolError(
            f"Failed to parse JSON: {exc}", code=PARSE_ERROR
        ) from exc

    if not isinstance(data, dict):
        raise JsonRpcProtocolError(
            "JSON-RPC message must be a JSON object", code=INVALID_REQUEST
        )

    if data.get("jsonrpc") != JSONRPC_VERSION:
        raise JsonRpcProtocolError(
            f"Invalid or missing jsonrpc version (expected {JSONRPC_VERSION})",
            code=INVALID_REQUEST,
        )

    # Response: has "result" or "error"
    if "result" in data or "error" in data:
        return JsonRpcResponse.from_dict(data)

    # Request or notification: has "method"
    if "method" not in data:
        raise JsonRpcProtocolError(
            "JSON-RPC message must contain 'method'", code=INVALID_REQUEST
        )

    if "id" in data:
        return JsonRpcRequest.from_dict(data)

    return JsonRpcNotification.from_dict(data)


def make_error_response(
    request_id: int | str | None,
    code: int,
    message: str,
    data: Any = None,
) -> dict[str, Any]:
    """Build a JSON-RPC error response dict (for transport-layer error replies)."""
    resp: dict[str, Any] = {
        "jsonrpc": JSONRPC_VERSION,
        "error": {"code": code, "message": message},
    }
    if request_id is not None:
        resp["id"] = request_id
    else:
        resp["id"] = None
    if data is not None:
        resp["error"]["data"] = data
    return resp
