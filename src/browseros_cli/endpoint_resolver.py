"""Endpoint selector for BrowserOS CLI.

Resolve a final MCP endpoint from explicit input + discovered candidates,
with structured decision trace and failure payload.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Sequence

from .port_discovery import ProbeResult
from .readiness import ReadinessResult, check_endpoint_readiness


@dataclass(slots=True, frozen=True)
class EndpointSelectionPolicy:
    """Policy knobs for endpoint selection.

    Attributes:
        timeout: Per-endpoint readiness timeout (seconds).
        retries: Additional retries for readiness checks.
        prefer_https: Prefer https endpoint when multiple are ready.
        prefer_lower_port: Prefer lower port when port can be parsed.
    """

    timeout: float = 2.0
    retries: int = 0
    prefer_https: bool = True
    prefer_lower_port: bool = True


@dataclass(slots=True, frozen=True)
class EndpointCandidate:
    endpoint: str
    source: str = "input"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(slots=True, frozen=True)
class EndpointSelectionFailure:
    code: str
    message: str
    decision_trace: list[str]
    explicit_endpoint: str | None
    checked: list[ReadinessResult]

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "message": self.message,
            "decision_trace": list(self.decision_trace),
            "explicit_endpoint": self.explicit_endpoint,
            "checked": [r.to_dict() for r in self.checked],
        }


@dataclass(slots=True, frozen=True)
class EndpointSelectionResult:
    ok: bool
    endpoint: str | None
    reason: str
    decision_trace: list[str]
    checked: list[ReadinessResult]
    failure: EndpointSelectionFailure | None = None

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "endpoint": self.endpoint,
            "reason": self.reason,
            "decision_trace": list(self.decision_trace),
            "checked": [r.to_dict() for r in self.checked],
            "failure": self.failure.to_dict() if self.failure else None,
        }


def _normalize_endpoint(value: str) -> str:
    return value.strip()


def _dedupe_preserve_order(items: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for raw in items:
        normalized = _normalize_endpoint(raw)
        if not normalized:
            continue
        if normalized in seen:
            continue
        seen.add(normalized)
        out.append(normalized)
    return out


def _extract_port(endpoint: str) -> int | None:
    if endpoint.startswith("https://"):
        default_port = 443
        rest = endpoint[len("https://") :]
    elif endpoint.startswith("http://"):
        default_port = 80
        rest = endpoint[len("http://") :]
    else:
        return None

    host_port = rest.split("/", 1)[0]
    if host_port.startswith("["):
        if "]" not in host_port:
            return default_port
        idx = host_port.rfind("]")
        suffix = host_port[idx + 1 :]
        if not suffix.startswith(":"):
            return default_port
        try:
            return int(suffix[1:])
        except ValueError:
            return None

    if ":" not in host_port:
        return default_port

    try:
        return int(host_port.rsplit(":", 1)[1])
    except ValueError:
        return None


def _rank_ready_endpoint(endpoint: str, policy: EndpointSelectionPolicy) -> tuple:
    is_https = endpoint.startswith("https://")
    port = _extract_port(endpoint)
    if port is None:
        port = 65536

    https_rank = 0 if (policy.prefer_https and is_https) else 1
    port_rank = port if policy.prefer_lower_port else -port
    return (https_rank, port_rank, endpoint)


def resolve_endpoint(
    *,
    explicit_endpoint: str | None,
    candidates: Sequence[str] | None = None,
    probe_results: Sequence[ProbeResult] | None = None,
    policy: EndpointSelectionPolicy | None = None,
) -> EndpointSelectionResult:
    """Resolve a final endpoint with structured trace.

    Priority:
    1) Explicit endpoint (if provided) and must pass readiness.
    2) Otherwise resolve from candidate endpoints + probe results.
    3) Choose deterministic winner from ready endpoints.
    """

    current_policy = policy or EndpointSelectionPolicy()
    trace: list[str] = []
    checked: list[ReadinessResult] = []

    explicit = _normalize_endpoint(explicit_endpoint) if explicit_endpoint else None

    if explicit:
        trace.append("explicit endpoint provided; validating readiness first")
        explicit_ready = check_endpoint_readiness(
            explicit,
            timeout=current_policy.timeout,
            retries=current_policy.retries,
        )
        checked.append(explicit_ready)
        if explicit_ready.ready:
            trace.append("explicit endpoint passed readiness; selected")
            return EndpointSelectionResult(
                ok=True,
                endpoint=explicit_ready.endpoint,
                reason="selected_explicit_ready",
                decision_trace=trace,
                checked=checked,
            )

        trace.append(
            f"explicit endpoint not ready: {explicit_ready.reason}; stop auto fallback"
        )
        failure = EndpointSelectionFailure(
            code="explicit_endpoint_not_ready",
            message="Explicit endpoint is not ready",
            decision_trace=trace,
            explicit_endpoint=explicit,
            checked=checked,
        )
        return EndpointSelectionResult(
            ok=False,
            endpoint=None,
            reason="explicit_endpoint_not_ready",
            decision_trace=trace,
            checked=checked,
            failure=failure,
        )

    trace.append("no explicit endpoint; start auto selection")

    gathered: list[str] = []
    if candidates:
        gathered.extend(candidates)
        trace.append(f"ingested {len(candidates)} endpoint candidates")

    if probe_results:
        probe_urls = [r.url for r in probe_results if r.reachable and r.url]
        gathered.extend(probe_urls)
        trace.append(
            f"ingested {len(probe_urls)} reachable endpoints from port discovery"
        )

    unique_candidates = _dedupe_preserve_order(gathered)
    if not unique_candidates:
        trace.append("no endpoint candidate available")
        failure = EndpointSelectionFailure(
            code="no_candidates",
            message="No endpoint candidates were provided or discovered",
            decision_trace=trace,
            explicit_endpoint=None,
            checked=checked,
        )
        return EndpointSelectionResult(
            ok=False,
            endpoint=None,
            reason="no_candidates",
            decision_trace=trace,
            checked=checked,
            failure=failure,
        )

    trace.append(f"deduplicated to {len(unique_candidates)} unique candidates")

    ready: list[ReadinessResult] = []
    for endpoint in unique_candidates:
        result = check_endpoint_readiness(
            endpoint,
            timeout=current_policy.timeout,
            retries=current_policy.retries,
        )
        checked.append(result)
        if result.ready:
            ready.append(result)

    if not ready:
        trace.append("no candidate passed readiness")
        failure = EndpointSelectionFailure(
            code="no_ready_endpoint",
            message="No ready endpoint found among candidates",
            decision_trace=trace,
            explicit_endpoint=None,
            checked=checked,
        )
        return EndpointSelectionResult(
            ok=False,
            endpoint=None,
            reason="no_ready_endpoint",
            decision_trace=trace,
            checked=checked,
            failure=failure,
        )

    if len(ready) == 1:
        selected = ready[0]
        trace.append("single ready endpoint found; selected directly")
        return EndpointSelectionResult(
            ok=True,
            endpoint=selected.endpoint,
            reason="selected_single_ready",
            decision_trace=trace,
            checked=checked,
        )

    trace.append(f"multiple ready endpoints found ({len(ready)}); applying ranking policy")
    sorted_ready = sorted(
        ready,
        key=lambda r: _rank_ready_endpoint(r.endpoint, current_policy),
    )
    selected = sorted_ready[0]
    trace.append("selected by deterministic ranking")

    return EndpointSelectionResult(
        ok=True,
        endpoint=selected.endpoint,
        reason="selected_ranked_ready",
        decision_trace=trace,
        checked=checked,
    )
