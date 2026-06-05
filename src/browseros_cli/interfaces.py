from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from .types_layered import BackendStatus, ToolInfo


class ModelRegistry(ABC):
    """Registry abstraction for backend registration and selection."""

    @abstractmethod
    def register(self, name: str, driver: type["BackendDriver"]) -> None:
        """Register backend driver class under a unique name."""

    @abstractmethod
    def get(self, name: str) -> type["BackendDriver"]:
        """Get backend driver class by name."""

    @abstractmethod
    def list(self) -> list[str]:
        """List all registered backend names."""


class BackendDriver(ABC):
    """Driver-layer lifecycle and MCP-facing capability contract."""

    @abstractmethod
    def ensure_ready(self) -> None:
        """Auto-bootstrap backend and MCP session so command layer is immediately usable."""

    @abstractmethod
    def start(self) -> None:
        """Start underlying backend resources (debug/admin flow, not normal prerequisite)."""

    @abstractmethod
    def stop(self) -> None:
        """Stop underlying backend resources."""

    @abstractmethod
    def status(self) -> BackendStatus:
        """Get current backend runtime status."""

    @abstractmethod
    def initialize(self) -> None:
        """Run MCP initialize handshake for the session."""

    @abstractmethod
    def list_tools(self) -> list[ToolInfo]:
        """Return MCP-exposed tool metadata."""

    @abstractmethod
    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        """Invoke an MCP tool by name with optional arguments."""

    @abstractmethod
    def shutdown(self) -> None:
        """Run MCP shutdown lifecycle step."""


class StdioTransport(ABC):
    """Transport-layer contract for stdio message exchange only (no business logic)."""

    @abstractmethod
    def connect(self) -> None:
        """Connect transport to remote endpoint/process."""

    @abstractmethod
    def send(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        """Send payload and optionally return response payload."""

    @abstractmethod
    def disconnect(self) -> None:
        """Disconnect transport and release resources."""
