from __future__ import annotations

import logging
from datetime import datetime
from collections.abc import Mapping
from typing import Any

from .driver_errors import SessionCreateError
from .driver_types import SessionHandle
from .interfaces import StdioTransport
from .mcp_call import CLIENT_INFO, CLIENT_PROTOCOL_VERSION
from .types_layered import ToolInfo

_logger = logging.getLogger(__name__)


def _extract_mcp_result_payload(response: Any) -> Any:
    """Normalize transport return shapes for MCP calls.

    Real stdio transport returns the JSON-RPC ``result`` payload directly,
    while some callers/mocks may still pass the full response envelope.
    Keep both shapes compatible.
    """
    if not isinstance(response, Mapping):
        return response

    if "result" in response and len(response) == 1:
        return response.get("result")

    if any(key in response for key in ("content", "structuredContent", "isError")):
        return dict(response)

    nested = response.get("result")
    if isinstance(nested, Mapping) and any(key in nested for key in ("content", "structuredContent", "isError")):
        return nested

    return dict(response)


class McpSessionDriver:
    """Minimal MCP session wrapper over abstract transport."""

    def __init__(self, transport: StdioTransport) -> None:
        self._transport = transport
        self._handle = SessionHandle()

    @property
    def handle(self) -> SessionHandle:
        return self._handle

    def ensure_ready(self, probe_with_list_tools: bool = True) -> SessionHandle:
        if self._handle.ready:
            return self._handle

        _logger.info("Initializing MCP session")

        try:
            self.initialize()
            if probe_with_list_tools:
                tools = self.list_tools()
                _logger.info("Session is ready, discovered %d tools", len(tools))
            else:
                _logger.info("Session is ready (no tool probe)")
            self._handle.ready = True
            self._handle.last_error = None
            self._handle.last_ready_at = datetime.now()
            return self._handle
        except Exception as exc:  # pragma: no cover - consolidated error mapping
            self._handle.ready = False
            self._handle.last_error = str(exc)
            _logger.error("Failed to ensure MCP session ready: %s", exc)
            raise SessionCreateError(f"failed to ensure mcp session ready: {exc}") from exc

    def initialize(self) -> None:
        if self._handle.initialized:
            return

        _logger.info("Sending MCP initialize handshake")
        # Keep initialize payload minimal and backend-agnostic.
        self._transport.send(
            {
                "method": "initialize",
                "params": {
                    "protocolVersion": CLIENT_PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": CLIENT_INFO,
                },
            }
        )
        send_notification = getattr(self._transport, "send_notification", None)
        if callable(send_notification):
            send_notification(
                {
                    "method": "notifications/initialized",
                    "params": {},
                }
            )
        self._handle.initialized = True

    def list_tools(self) -> list[ToolInfo]:
        _logger.info("Listing MCP tools")
        response = self._transport.send({"method": "tools/list", "params": {}}) or {}
        if isinstance(response, dict) and isinstance(response.get("tools"), list):
            tools_raw = response.get("tools", [])
        else:
            result = response.get("result") if isinstance(response, dict) else None
            tools_raw = result.get("tools", []) if isinstance(result, dict) else []

        tools: list[ToolInfo] = []
        for item in tools_raw:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            if not isinstance(name, str) or not name:
                continue
            tools.append(
                ToolInfo(
                    name=name,
                    description=item.get("description") if isinstance(item.get("description"), str) else None,
                    input_schema=item.get("inputSchema") if isinstance(item.get("inputSchema"), dict) else None,
                )
            )
        _logger.debug("Discovered %d tools: %s", len(tools), [t.name for t in tools])
        return tools

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        _logger.info("Calling MCP tool: %s", name)
        params: dict[str, Any] = {"name": name}
        if arguments is not None:
            params["arguments"] = arguments

        response = self._transport.send({"method": "tools/call", "params": params})
        result = _extract_mcp_result_payload(response)
        _logger.debug("Tool %s returned result type=%s", name, type(result).__name__)
        return result
