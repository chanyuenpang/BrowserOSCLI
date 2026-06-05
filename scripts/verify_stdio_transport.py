from __future__ import annotations

import tempfile
from pathlib import Path

from browseros_cli.stdio_transport import SubprocessStdioTransport


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        backend = Path(tmp) / "echo_backend.py"
        backend.write_text(
            """
import json
import sys

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    if req.get("method") == "ping":
        out = {"jsonrpc": "2.0", "id": req["id"], "result": {"pong": True}}
    else:
        out = {
            "jsonrpc": "2.0",
            "id": req.get("id"),
            "error": {"code": -32601, "message": "method not found"},
        }
    sys.stdout.write(json.dumps(out) + "\\n")
    sys.stdout.flush()
""".strip()
        )

        transport = SubprocessStdioTransport(
            command="python3",
            args=[str(backend)],
            timeout=3.0,
        )
        transport.connect()
        try:
            response = transport.send({"method": "ping", "params": {"x": 1}})
            assert response is not None
            assert response["result"] == {"pong": True}
            print("OK: stdio json-rpc transport ping success")
        finally:
            transport.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
