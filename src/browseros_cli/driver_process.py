from __future__ import annotations

import logging
import threading
from datetime import datetime
from typing import Any

from .driver_errors import LaunchFailedError, NotReadyError, SubprocessCrashError
from .driver_session import McpSessionDriver
from .driver_types import DriverOptions, DriverResult, EnsureReadyOptions, ProcessHandle
from .interfaces import BackendDriver, StdioTransport
from .stdio_transport import SubprocessStdioTransport
from .types_layered import BackendStatus, ToolInfo

_logger = logging.getLogger(__name__)


class ChromeDevToolsMcpDriver(BackendDriver):
    """Compatibility process/session driver for legacy stdio MCP backends."""

    def __init__(self, options: DriverOptions) -> None:
        self._options = options
        self._transport: StdioTransport | None = None
        self._process = ProcessHandle()
        self._session: McpSessionDriver | None = None
        self._ready_lock = threading.Lock()

    def ensure_ready(self, options: EnsureReadyOptions | None = None) -> None:
        opts = options or EnsureReadyOptions()
        if self._is_ready():
            return

        _logger.info("Ensuring driver is ready (backend=%s)", self._options.backend_name)

        with self._ready_lock:
            if self._is_ready():
                return

            if self._transport is None:
                self.start_process()

            if self._session is None:
                if self._transport is None:
                    raise NotReadyError("transport unavailable after process start")
                self._session = McpSessionDriver(self._transport)

            self._session.ensure_ready(probe_with_list_tools=opts.probe_with_list_tools)

        _logger.info("Driver is ready")

    def start(self) -> None:
        self.start_process()

    def start_process(self) -> DriverResult:
        if self._transport is not None and self._process.running:
            return DriverResult(ok=True, message="already running")

        _logger.info(
            "Starting backend process: %s %s",
            self._options.command,
            " ".join(self._options.args),
        )

        transport = SubprocessStdioTransport(
            command=[self._options.command, *self._options.args],
            env=self._options.env,
            cwd=str(self._options.cwd) if self._options.cwd is not None else None,
            default_timeout=self._options.timeout,
        )
        try:
            transport.connect()
        except Exception as exc:
            _logger.error("Failed to start backend process: %s", exc)
            raise LaunchFailedError(f"failed to start backend process: {exc}") from exc

        self._transport = transport
        self._session = None

        proc = getattr(transport, "_process", None)
        self._process.running = True
        self._process.started_at = datetime.now()
        self._process.exit_code = None
        self._process.pid = proc.pid if proc is not None else None

        _logger.info("Backend process started (pid=%d)", self._process.pid)
        return DriverResult(ok=True, message="process started", data={"pid": self._process.pid})

    def stop(self) -> None:
        self.stop_process()

    def stop_process(self) -> DriverResult:
        exit_code_before: int | None = None
        stderr_tail: str | None = None
        if self._transport is not None:
            self._transport.disconnect()
            exit_code_before = getattr(self._transport, "last_exit_code", None)
            stderr_tail = getattr(self._transport, "stderr_tail", None)

        self._transport = None
        self._session = None
        self._process.running = False
        self._process.exit_code = exit_code_before
        self._process.pid = None

        if exit_code_before is not None and exit_code_before != 0:
            _logger.warning(
                "Backend process exited with non-zero code=%d", exit_code_before
            )
        else:
            _logger.info("Backend process stopped (exit_code=%s)", exit_code_before)

        return DriverResult(ok=True, message="process stopped")

    def status(self) -> BackendStatus:
        state = "ready" if self._is_ready() else ("running" if self._process.running else "stopped")
        return BackendStatus(
            pid=self._process.pid,
            running=self._process.running,
            state=state,
            exit_code=self._process.exit_code,
            error=self._session.handle.last_error if self._session is not None else None,
            last_message_at=self._session.handle.last_ready_at if self._session is not None else None,
        )

    def initialize(self) -> None:
        self.ensure_ready(EnsureReadyOptions(probe_with_list_tools=False))

    def list_tools(self) -> list[ToolInfo]:
        self.ensure_ready()
        if self._session is None:
            raise NotReadyError("session unavailable")
        return self._session.list_tools()

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        self.ensure_ready()
        if self._session is None:
            raise NotReadyError("session unavailable")
        return self._session.call_tool(name=name, arguments=arguments)

    def shutdown(self) -> None:
        self.stop_process()

    def _is_ready(self) -> bool:
        return self._transport is not None and self._session is not None and self._session.handle.ready
