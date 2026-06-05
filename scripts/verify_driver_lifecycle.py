#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from browseros_cli.driver_process import ChromeDevToolsMcpDriver
from browseros_cli.driver_types import DriverOptions


def main() -> int:
    mock = ROOT / "scripts" / "mock_mcp_backend.py"

    driver = ChromeDevToolsMcpDriver(
        DriverOptions(
            command=sys.executable,
            args=[str(mock)],
            timeout=5,
        )
    )

    tools = driver.list_tools()
    assert any(t.name == "echo" for t in tools), "echo tool missing"

    result = driver.call_tool("echo", {"text": "hello"})
    content = (result or {}).get("content", [])
    assert content and content[0].get("text") == "hello", "echo output mismatch"

    stopped = driver.stop_process()
    assert stopped.ok, "stop process failed"

    print("driver lifecycle verification passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
