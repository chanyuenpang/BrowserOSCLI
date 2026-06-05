"""Unified output envelope for BrowserOSCLI."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any

from .errors import ErrorPayload


@dataclass(slots=True)
class OutputEnvelope:
    ok: bool
    command: str
    summary: str
    data: dict[str, Any] | list[Any] | None
    meta: dict[str, Any]
    error: ErrorPayload | None

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if self.error is not None:
            payload["error"] = self.error.to_dict()
        else:
            payload["error"] = None
        return payload


def emit(envelope: OutputEnvelope, *, json_output: bool = False) -> None:
    if json_output:
        print(json.dumps(envelope.as_dict(), ensure_ascii=False, indent=2))
        return

    status = "OK" if envelope.ok else "ERROR"
    print(f"[{status}] {envelope.command}: {envelope.summary}")
    if envelope.error:
        print(f"error.code={envelope.error.code}")
        if envelope.error.category:
            print(f"error.category={envelope.error.category}")
        if envelope.error.tool:
            print(f"error.tool={envelope.error.tool}")
        print(f"error.message={envelope.error.message}")
        if envelope.error.hint:
            print(f"error.hint={envelope.error.hint}")
    if envelope.meta:
        print(f"meta={json.dumps(envelope.meta, ensure_ascii=False)}")
    if envelope.data is not None:
        print(f"data={json.dumps(envelope.data, ensure_ascii=False)}")
