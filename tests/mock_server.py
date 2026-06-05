#!/usr/bin/env python3
"""Mock JSON-RPC stdio server for transport testing.

Listens on stdin, responds to simple requests on stdout.
Supports:
- "ping" → {"result": "pong"}
- "echo" → {"result": <params>}
- Any other method → error response
"""

from __future__ import annotations

import json as _json
import sys


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        try:
            data = _json.loads(line)
        except _json.JSONDecodeError:
            # Can't parse → error response without id
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            }
            sys.stdout.write(_json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        if not isinstance(data, dict):
            continue

        request_id = data.get("id")
        method = data.get("method", "")
        params = data.get("params", {})

        if method == "ping":
            resp = {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": "pong",
            }
        elif method == "echo":
            resp = {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": params,
            }
        elif method == "slow":
            # Simulate a slow response (test timeout)
            import time
            time.sleep(10)
            resp = {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": "slow_done",
            }
        elif method == "error_test":
            resp = {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32000,
                    "message": "Intentional test error",
                },
            }
        else:
            resp = {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32601,
                    "message": f"Method not found: {method}",
                },
            }

        sys.stdout.write(_json.dumps(resp) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
