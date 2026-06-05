"""Readiness checking for MCP endpoints.

This module provides lightweight, structured readiness checks that go beyond
simple TCP reachability. It is intentionally standalone so endpoint selection
logic can reuse it without coupling to CLI command handlers.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from .mcp_call import CLIENT_INFO, CLIENT_PROTOCOL_VERSION, JSONRPC_VERSION, resolve_endpoint


@dataclass(slots=True, frozen=True)
class ReadinessResult:
    endpoint: str
    ready: bool
    reason: str
    checked_at: str
    latency_ms: float | None = None
    status_code: int | None = None
    raw_response: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_ready_payload(payload: dict[str, Any]) -> tuple[bool, str]:
    if payload.get("jsonrpc") != JSONRPC_VERSION:
        return False, "invalid_jsonrpc_version"

    if payload.get("error") is not None:
        error = payload.get("error")
        if isinstance(error, dict):
            message = str(error.get("message") or "remote_error")
            code = error.get("code")
            return False, f"remote_error: {message} (code={code})"
        return False, "remote_error"

    if "result" not in payload:
        return False, "missing_result"

    return True, "ok"


def check_endpoint_readiness(
    endpoint: str | None,
    *,
    timeout: float = 2.0,
    retries: int = 0,
) -> ReadinessResult:
    """Check whether an MCP endpoint is truly ready.

    Strategy:
    - POST a minimal JSON-RPC request (`tools/list`) to endpoint.
    - Parse/validate response contract.
    - Return structured ready/not-ready result with reasons.

    Args:
        endpoint: Candidate MCP endpoint URL.
        timeout: Per-attempt timeout (seconds), must be > 0.
        retries: Additional retries after first attempt, must be >= 0.

    Returns:
        ReadinessResult with stable fields for resolver reuse.
    """
    endpoint_value = resolve_endpoint(endpoint)

    if timeout <= 0:
        return ReadinessResult(
            endpoint=endpoint_value,
            ready=False,
            reason="invalid_timeout",
            checked_at=_utc_now_iso(),
        )

    if retries < 0:
        return ReadinessResult(
            endpoint=endpoint_value,
            ready=False,
            reason="invalid_retries",
            checked_at=_utc_now_iso(),
        )

    payload = {
        "jsonrpc": JSONRPC_VERSION,
        "id": "browseros-cli-readiness-init-1",
        "method": "initialize",
        "params": {
            "protocolVersion": CLIENT_PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": CLIENT_INFO,
        },
    }

    body = json.dumps(payload).encode("utf-8")
    attempts = retries + 1
    last_result: ReadinessResult | None = None

    for _ in range(attempts):
        started = time.monotonic()
        request = urllib.request.Request(
            endpoint_value,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )

        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                status = getattr(response, "status", None)
                text = response.read().decode("utf-8")

            latency = (time.monotonic() - started) * 1000

            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                last_result = ReadinessResult(
                    endpoint=endpoint_value,
                    ready=False,
                    reason="invalid_json_response",
                    checked_at=_utc_now_iso(),
                    latency_ms=latency,
                    status_code=status,
                    raw_response={"text": text[:400]},
                )
                continue

            if not isinstance(data, dict):
                last_result = ReadinessResult(
                    endpoint=endpoint_value,
                    ready=False,
                    reason="invalid_response_type",
                    checked_at=_utc_now_iso(),
                    latency_ms=latency,
                    status_code=status,
                    raw_response={"summary": str(type(data))},
                )
                continue

            ready, reason = _is_ready_payload(data)
            if ready:
                return ReadinessResult(
                    endpoint=endpoint_value,
                    ready=True,
                    reason="ok",
                    checked_at=_utc_now_iso(),
                    latency_ms=latency,
                    status_code=status,
                    raw_response=None,
                )

            last_result = ReadinessResult(
                endpoint=endpoint_value,
                ready=False,
                reason=reason,
                checked_at=_utc_now_iso(),
                latency_ms=latency,
                status_code=status,
                raw_response=data,
            )
            continue

        except urllib.error.HTTPError as exc:
            last_result = ReadinessResult(
                endpoint=endpoint_value,
                ready=False,
                reason=f"http_error_{exc.code}",
                checked_at=_utc_now_iso(),
                latency_ms=(time.monotonic() - started) * 1000,
                status_code=exc.code,
            )
            continue
        except urllib.error.URLError as exc:
            message = str(getattr(exc, "reason", exc))
            lowered = message.lower()
            if "timed out" in lowered:
                reason = "timeout"
            elif "connection refused" in lowered:
                reason = "connection_refused"
            else:
                reason = f"network_error: {message}"

            last_result = ReadinessResult(
                endpoint=endpoint_value,
                ready=False,
                reason=reason,
                checked_at=_utc_now_iso(),
                latency_ms=(time.monotonic() - started) * 1000,
            )
            continue
        except TimeoutError:
            last_result = ReadinessResult(
                endpoint=endpoint_value,
                ready=False,
                reason="timeout",
                checked_at=_utc_now_iso(),
                latency_ms=(time.monotonic() - started) * 1000,
            )
            continue
        except Exception as exc:  # pragma: no cover - defensive
            last_result = ReadinessResult(
                endpoint=endpoint_value,
                ready=False,
                reason=f"unexpected_error: {exc}",
                checked_at=_utc_now_iso(),
                latency_ms=(time.monotonic() - started) * 1000,
            )
            continue

    return last_result or ReadinessResult(
        endpoint=endpoint_value,
        ready=False,
        reason="check_not_executed",
        checked_at=_utc_now_iso(),
    )
