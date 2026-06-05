"""JSON-RPC stdio transport layer.

Implements interface `StdioTransport` using a subprocess managed over
stdin/stdout with newline-delimited JSON framing.

Architecture:
- Reader thread: continuously reads stdout, parses JSON-RPC responses,
  dispatches them to pending request waiters.
- Main thread: writes request payloads to stdin, blocks on a per-request
  event until the matching response arrives (or times out).
- Request ID generation: atomic counter (thread‑safe).
"""

from __future__ import annotations

import json as _json
import logging
import os
import selectors
import subprocess
import sys
import threading
import time as _time
from queue import Empty, Queue
from typing import Any, Mapping

from .interfaces import StdioTransport as _StdioTransportABC
from .jsonrpc import (
    JSONRPC_VERSION,
    TRANSPORT_CLOSED,
    JsonRpcErrorPayload,
    JsonRpcProtocolError,
    JsonRpcRequest,
    JsonRpcResponse,
    JsonRpcTimeoutError,
    JsonRpcTransportClosed,
    make_error_response,
    parse_message,
)

_logger = logging.getLogger(__name__)

# Sentinel for clean reader shutdown
_READER_STOP = object()


class _PendingRequest:
    """Tracks a single in-flight JSON-RPC request."""

    __slots__ = ("id", "event", "result", "error")

    def __init__(self, request_id: int) -> None:
        self.id = request_id
        self.event = threading.Event()
        self.result: Any = None
        self.error: JsonRpcErrorPayload | None = None

    def set_response(self, response: JsonRpcResponse) -> None:
        if response.is_error:
            self.error = response.error
        else:
            self.result = response.result
        self.event.set()

    def set_exception(self, exc: Exception) -> None:
        self.error = JsonRpcErrorPayload(
            code=TRANSPORT_CLOSED,
            message=str(exc),
            data={"type": exc.__class__.__name__},
        )
        self.event.set()


class _RequestIdGen:
    """Thread-safe monotonic request-id counter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._next = 1

    def next(self) -> int:
        with self._lock:
            rid = self._next
            self._next += 1
            return rid


class StdioTransport(_StdioTransportABC):
    """JSON-RPC over subprocess stdin/stdout with newline-delimited framing.

    Usage::

        transport = StdioTransport(command=["npx", "-y", "chrome-devtools-mcp@latest"])
        transport.connect()
        try:
            result = transport.send({
                "jsonrpc": "2.0",
                "method": "tools/list",
                "id": transport.next_id(),
            })
            print(result)
        finally:
            transport.disconnect()
    """

    def __init__(
        self,
        command: list[str] | str,
        *,
        env: Mapping[str, str] | None = None,
        cwd: str | None = None,
        default_timeout: float = 30.0,
    ) -> None:
        self._command: list[str] = (
            command if isinstance(command, list) else [command]
        )
        self._env: dict[str, str] = {**os.environ, **(env or {})}
        self._cwd: str | None = cwd
        self._default_timeout = default_timeout

        self._process: subprocess.Popen[bytes] | None = None
        self._reader_thread: threading.Thread | None = None
        self._id_gen = _RequestIdGen()
        self._pending: dict[int, _PendingRequest] = {}
        self._pending_lock = threading.Lock()
        self._reader_queue: "Queue[JsonRpcResponse | object]" = Queue()
        self._shutting_down = threading.Event()
        self._started = threading.Event()
        self._reader_error: str | None = None

    # ── Public API ─────────────────────────────────────────────────

    def connect(self) -> None:
        """Spawn the subprocess and start the stdout reader thread."""
        if self._process is not None:
            return  # already connected

        _logger.info("Spawning subprocess: %s", self._command)
        try:
            self._process = subprocess.Popen(
                self._command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=self._env,
                cwd=self._cwd,
                bufsize=0,
            )
        except FileNotFoundError as exc:
            _logger.error("Command not found: %s", self._command[0])
            raise RuntimeError(
                f"Command not found: {self._command[0]!r}"
            ) from exc
        except PermissionError as exc:
            _logger.error("Permission denied: %s", self._command[0])
            raise RuntimeError(
                f"Permission denied: {self._command[0]!r}"
            ) from exc

        _logger.info("Subprocess started, pid=%d", self._process.pid)

        self._shutting_down.clear()
        self._started.clear()
        self._reader_error = None
        self._last_exit_code: int | None = None
        self._stderr_lines: list[str] = []
        self._stderr_fragment = ""

        self._reader_thread = threading.Thread(
            target=self._reader_loop,
            name="browseros-stdio-reader",
            daemon=True,
        )
        self._reader_thread.start()

        # Wait for reader thread to signal it's ready
        if not self._started.wait(timeout=5.0):
            _logger.error("Transport reader thread failed to start within 5s")
            self.disconnect()
            raise RuntimeError("Transport reader thread failed to start")

    def send(
        self,
        payload: dict[str, Any],
        *,
        timeout: float | None = None,
    ) -> dict[str, Any] | None:
        """Send a JSON-RPC request and wait for the matching response.

        Args:
            payload: A JSON-RPC request dict.  Must contain ``id`` (int or str).
                     The transport will set ``jsonrpc`` if missing.
            timeout: Per-call timeout in seconds. Defaults to constructor value.

        Returns:
            The ``result`` from the response, or raises an exception on error.

        Raises:
            JsonRpcProtocolError: Protocol-level error from server.
            JsonRpcTimeoutError: Response did not arrive within timeout.
            JsonRpcTransportClosed: Transport is shut down.
            RuntimeError: Transport is not connected.
        """
        if self._process is None:
            raise RuntimeError("Transport not connected (call connect() first)")

        if self._shutting_down.is_set():
            raise JsonRpcTransportClosed("Transport is shutting down")

        effective_timeout = timeout if timeout is not None else self._default_timeout

        # Determine request id
        request_id: int | str | None = payload.get("id")
        if request_id is None:
            request_id = self._id_gen.next()
            payload = {**payload, "id": request_id}

        if "jsonrpc" not in payload:
            payload = {**payload, "jsonrpc": JSONRPC_VERSION}

        method = payload.get("method", "?")
        _logger.info("Sending request id=%s method=%s", request_id, method)
        _logger.debug("Request payload: %s", _json.dumps(payload, ensure_ascii=False)[:300])

        # Register pending request
        pending = _PendingRequest(request_id)
        with self._pending_lock:
            self._pending[request_id] = pending

        try:
            # Write to stdin
            line = _json.dumps(payload, ensure_ascii=False, default=str) + "\n"
            data = line.encode("utf-8")
            try:
                proc = self._process
                assert proc is not None and proc.stdin is not None
                proc.stdin.write(data)
                proc.stdin.flush()
            except (BrokenPipeError, OSError) as exc:
                _logger.error("Cannot write to transport stdin: %s", exc)
                raise JsonRpcTransportClosed(
                    f"Cannot write to transport stdin: {exc}"
                ) from exc

            # Wait for response
            if not pending.event.wait(timeout=effective_timeout):
                with self._pending_lock:
                    self._pending.pop(request_id, None)
                _logger.error("Request id=%s timed out after %ss", request_id, effective_timeout)
                raise JsonRpcTimeoutError(
                    f"Request id={request_id} timed out after {effective_timeout}s"
                )

            # Check for error
            if pending.error is not None:
                _logger.error(
                    "Request id=%s failed: code=%s message=%s",
                    request_id,
                    pending.error.code,
                    pending.error.message,
                )
                raise JsonRpcProtocolError(
                    pending.error.message, code=pending.error.code
                )

            _logger.info("Request id=%s completed successfully", request_id)
            return pending.result

        finally:
            with self._pending_lock:
                self._pending.pop(request_id, None)

    def send_notification(self, payload: dict[str, Any]) -> None:
        """Send a JSON-RPC notification (no response expected).

        Raises:
            JsonRpcTransportClosed: Transport is shut down.
            RuntimeError: Transport is not connected.
        """
        if self._process is None:
            raise RuntimeError("Transport not connected (call connect() first)")

        if self._shutting_down.is_set():
            raise JsonRpcTransportClosed("Transport is shutting down")

        if "jsonrpc" not in payload:
            payload = {**payload, "jsonrpc": JSONRPC_VERSION}

        line = _json.dumps(payload, ensure_ascii=False, default=str) + "\n"
        data = line.encode("utf-8")
        try:
            proc = self._process
            assert proc is not None and proc.stdin is not None
            proc.stdin.write(data)
            proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise JsonRpcTransportClosed(
                f"Cannot write notification to transport stdin: {exc}"
            ) from exc

    def disconnect(self) -> None:
        """Gracefully shut down the transport: close stdin, terminate subprocess,
        join the reader thread, and release all pending requests.

        Captures subprocess exit code and stderr tail for post-mortem diagnostics.
        """
        if self._process is None:
            return

        proc = self._process
        _logger.info("Disconnecting transport (pid=%d)", proc.pid)

        # Best-effort stderr capture without blocking shutdown
        self._drain_stderr()

        # Signal shutdown
        self._shutting_down.set()

        # Close stdin to signal the subprocess
        try:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass

        # Terminate subprocess if still running
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3.0)
                except subprocess.TimeoutExpired:
                    _logger.warning("Process %d did not terminate, sending SIGKILL", proc.pid)
                    proc.kill()
                    proc.wait(timeout=2.0)
        except (ProcessLookupError, OSError):
            pass

        # Capture final stderr tail without risking a blocking read
        self._drain_stderr()

        # Capture exit code
        exit_code = proc.poll()
        self._last_exit_code = exit_code
        if exit_code is not None and exit_code != 0:
            stderr_text = self.stderr_tail
            _logger.warning(
                "Subprocess pid=%d exited with code=%d stderr_tail=%s",
                proc.pid,
                exit_code,
                (stderr_text or "")[:200],
            )
        else:
            _logger.info("Subprocess pid=%d exited with code=%d", proc.pid, exit_code)

        # Cancel all pending requests
        with self._pending_lock:
            pending = list(self._pending.values())
            self._pending.clear()
        for p in pending:
            p.set_exception(
                JsonRpcTransportClosed("Transport disconnected")
            )

        # Join reader thread
        if self._reader_thread and self._reader_thread.is_alive():
            self._reader_thread.join(timeout=2.0)

        self._process = None
        self._reader_thread = None

    def is_connected(self) -> bool:
        """Return True if the transport is connected and the subprocess is alive."""
        if self._process is None:
            return False
        return self._process.poll() is None and not self._shutting_down.is_set()

    def next_id(self) -> int:
        """Return the next request id (useful for building payloads manually)."""
        return self._id_gen.next()

    @property
    def process(self) -> subprocess.Popen[bytes] | None:
        return self._process

    @property
    def last_exit_code(self) -> int | None:
        """Exit code of the last subprocess (available after disconnect)."""
        return getattr(self, "_last_exit_code", None)

    @property
    def stderr_tail(self) -> str | None:
        """Tail of captured stderr output (up to 500 chars)."""
        lines: list[str] = getattr(self, "_stderr_lines", [])
        fragment: str = getattr(self, "_stderr_fragment", "")
        tail_parts = lines[-20:]
        if fragment:
            tail_parts = [*tail_parts, fragment[-200:]]
        if not tail_parts:
            return None
        tail = "\n".join(tail_parts)
        return tail[-500:] if len(tail) > 500 else tail

    # ── Internal ───────────────────────────────────────────────────

    def _drain_stderr(self) -> None:
        """Best-effort, non-blocking drain of stderr into ``_stderr_lines``.

        Important: never block shutdown waiting for a newline or EOF from stderr.
        We only read bytes that are already available at the OS level.
        """
        proc = self._process
        if proc is None or proc.stderr is None:
            return

        lines: list[str] = getattr(self, "_stderr_lines", [])
        pending_fragment: str = getattr(self, "_stderr_fragment", "")

        try:
            stderr_fd = proc.stderr.fileno()
        except (AttributeError, OSError, ValueError):
            return

        selector = selectors.DefaultSelector()
        try:
            selector.register(stderr_fd, selectors.EVENT_READ)
            chunks: list[bytes] = []

            while True:
                ready = selector.select(timeout=0)
                if not ready:
                    break

                try:
                    chunk = os.read(stderr_fd, 4096)
                except (BlockingIOError, InterruptedError):
                    break
                except OSError:
                    break

                if not chunk:
                    break
                chunks.append(chunk)

            if not chunks:
                return

            text = pending_fragment + b"".join(chunks).decode("utf-8", errors="replace")
            parts = text.splitlines(keepends=True)
            new_fragment = ""

            if parts and not parts[-1].endswith(("\n", "\r")):
                new_fragment = parts.pop()

            for part in parts:
                line = part.rstrip("\n\r")
                if line:
                    lines.append(line)
                    _logger.debug("stderr: %s", line[:200])

            self._stderr_fragment = new_fragment
            self._stderr_lines = lines[-200:]
        finally:
            try:
                selector.close()
            except Exception:
                pass

    def _reader_loop(self) -> None:
        """Read lines from subprocess stdout, parse JSON-RPC, dispatch responses."""
        proc = self._process
        if proc is None or proc.stdout is None:
            self._reader_error = "No stdout stream"
            self._started.set()
            return

        self._started.set()

        try:
            for line_bytes in proc.stdout:
                if self._shutting_down.is_set():
                    break

                line = line_bytes.decode("utf-8").rstrip("\n").rstrip("\r")
                if not line:
                    continue  # skip empty lines (keep-alive, etc.)

                _logger.debug("Received: %s", line[:200])

                try:
                    message = parse_message(line)
                except JsonRpcProtocolError as exc:
                    _logger.warning("Parse error: %s (raw=%s)", exc, line[:200])
                    continue

                if isinstance(message, JsonRpcResponse):
                    self._dispatch_response(message)
                elif isinstance(message, JsonRpcRequest):
                    # Server-initiated request (unusual but valid)
                    _logger.debug("Server request received: method=%s", message.method)
                elif hasattr(message, "method"):
                    # Notification — no response needed
                    _logger.debug("Notification received: method=%s", message.method)

        except (BrokenPipeError, OSError, ValueError) as exc:
            if not self._shutting_down.is_set():
                _logger.error("Reader loop error (broken pipe): %s", exc)
                self._reader_error = str(exc)
        except Exception as exc:
            _logger.error("Unexpected reader error: %s", exc, exc_info=True)
            self._reader_error = str(exc)
        finally:
            # Drain stderr before failing pending requests
            self._drain_stderr()
            # If the subprocess exits while requests are pending, provide exit code context
            exit_code = proc.poll() if proc else None
            reason = "Transport subprocess ended unexpectedly"
            if exit_code is not None:
                reason += f" (exit code={exit_code})"
                self._last_exit_code = exit_code
            self._fail_all_pending(reason)

    def _dispatch_response(self, response: JsonRpcResponse) -> None:
        """Route a JSON-RPC response to the matching pending request."""
        response_id = response.id
        if response_id is None:
            _logger.warning("Response without id: %r", response)
            return

        with self._pending_lock:
            pending = self._pending.get(response_id)
            if pending is None:
                _logger.debug("No pending request for id=%s", response_id)
                return
            # Remove to avoid double dispatch
            del self._pending[response_id]

        pending.set_response(response)

    def _fail_all_pending(self, reason: str) -> None:
        with self._pending_lock:
            pending = list(self._pending.values())
            self._pending.clear()
        exc = JsonRpcTransportClosed(reason)
        for p in pending:
            p.set_exception(exc)


# Convenience alias for consumers that expect a class named SubprocessStdioTransport
SubprocessStdioTransport = StdioTransport
