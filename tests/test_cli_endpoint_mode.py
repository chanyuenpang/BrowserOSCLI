from __future__ import annotations

import argparse

import pytest

from browseros_cli import cli
from browseros_cli.config import GlobalConfig
from browseros_cli.errors import CLIError
from browseros_cli.types import HandlerResult


def _dummy_args(command: str = "doctor") -> argparse.Namespace:
    return argparse.Namespace(command=command)


def _dummy_handler(config: GlobalConfig, args: argparse.Namespace) -> HandlerResult:
    return HandlerResult(summary="ok", data={"ok": True}, meta={})


def _parser_with_handler(handler):
    parser = argparse.ArgumentParser(prog="browseros-cli")
    parser.add_argument("--json", action="store_true", dest="json_output")
    parser.add_argument("--endpoint", type=str, default=None)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--debug", action="store_true", dest="debug")
    sub = parser.add_subparsers(dest="command")
    doctor = sub.add_parser("doctor")
    doctor.set_defaults(handler=handler)
    return parser


class TestResolveRuntimeEndpoint:
    def test_no_endpoint_prefers_auto_discovered_endpoint(self, monkeypatch: pytest.MonkeyPatch) -> None:
        config = GlobalConfig(json_output=False, endpoint=None, timeout=30.0, verbose=False, debug=False)

        class _Sel:
            ok = True
            endpoint = "http://127.0.0.1:9201/mcp"
            reason = "auto_discovered"
            decision_trace = ["auto"]
            checked = []
            failure = None

        monkeypatch.setattr(cli, "resolve_endpoint", lambda **kwargs: _Sel())

        endpoint, meta = cli._resolve_runtime_endpoint(config, _dummy_args())
        assert endpoint == "http://127.0.0.1:9201/mcp"
        assert meta["runtime"]["mode"] == "endpoint"
        assert meta["runtime"]["explicit_endpoint"] is False
        assert meta["endpoint_resolution"]["discovery"]["auto_discovery"] is True

    def test_no_endpoint_uses_compat_fallback_when_auto_discovery_fails(self, monkeypatch: pytest.MonkeyPatch) -> None:
        config = GlobalConfig(json_output=False, endpoint=None, timeout=30.0, verbose=False, debug=False)

        class _Sel:
            ok = False
            endpoint = None
            reason = "no_ready_endpoint"
            decision_trace = ["auto", "fallback"]
            checked = []
            failure = None

        monkeypatch.setattr(cli, "resolve_endpoint", lambda **kwargs: _Sel())

        endpoint, meta = cli._resolve_runtime_endpoint(config, _dummy_args())
        assert endpoint is None
        assert meta["runtime"]["mode"] == "compat_stdio_fallback"
        assert meta["runtime"]["explicit_endpoint"] is False

    def test_explicit_endpoint_calls_resolver(self, monkeypatch: pytest.MonkeyPatch) -> None:
        config = GlobalConfig(
            json_output=False,
            endpoint="http://127.0.0.1:9200/mcp",
            timeout=30.0,
            verbose=False,
            debug=False,
        )

        captured: dict[str, object] = {}

        def fake_resolve_endpoint(*, explicit_endpoint, candidates, probe_results, policy):
            captured["explicit_endpoint"] = explicit_endpoint
            captured["candidates"] = candidates
            captured["probe_results"] = probe_results
            captured["policy"] = policy

            class _Sel:
                ok = True
                endpoint = explicit_endpoint
                reason = "explicit_ready"
                decision_trace = ["explicit"]
                checked = []
                failure = None

            return _Sel()

        monkeypatch.setattr(cli, "resolve_endpoint", fake_resolve_endpoint)

        endpoint, meta = cli._resolve_runtime_endpoint(config, _dummy_args("health"))
        assert endpoint == "http://127.0.0.1:9200/mcp"
        assert captured["explicit_endpoint"] == "http://127.0.0.1:9200/mcp"
        assert meta["runtime"]["mode"] == "endpoint"


class TestCompatStdioBackendOptions:
    def test_compat_stdio_backend_targets_chrome_devtools_mcp(self) -> None:
        options = cli._browseros_compat_stdio_driver_options(timeout=12.5)
        assert options.command == "npx"
        assert options.args == ["-y", "chrome-devtools-mcp@latest"]
        assert options.timeout == 12.5
        assert options.backend_name == "chrome-devtools-mcp-compat"


class TestMainWithoutEndpoint:
    def test_main_uses_auto_discovered_endpoint_when_available(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When no --endpoint is given, main prefers auto-discovered BrowserOS MCP."""
        calls: dict[str, object] = {}

        def fake_resolve_runtime_endpoint(config, args):
            calls["resolve_called"] = True
            return "http://127.0.0.1:9201/mcp", {"runtime": {"mode": "endpoint", "explicit_endpoint": False}}

        monkeypatch.setattr(cli, "_build_parser", lambda: _parser_with_handler(_dummy_handler))
        monkeypatch.setattr(cli, "_resolve_runtime_endpoint", fake_resolve_runtime_endpoint)
        monkeypatch.setattr(cli, "emit", lambda envelope, json_output: calls.setdefault("envelope", envelope))

        exit_code = cli.main(["doctor"])
        assert exit_code == 0
        assert calls.get("resolve_called") is True
        assert calls["envelope"].meta["runtime"]["mode"] == "endpoint"

    def test_main_falls_back_to_compat_driver_when_auto_discovery_fails(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls: dict[str, object] = {}

        def fake_resolve_runtime_endpoint(config, args):
            calls["resolve_called"] = True
            return None, {"runtime": {"mode": "compat_stdio_fallback", "explicit_endpoint": False}}

        def fake_driver_shutdown(self):
            calls["driver_shutdown"] = True

        monkeypatch.setattr(cli, "_build_parser", lambda: _parser_with_handler(_dummy_handler))
        monkeypatch.setattr(cli, "_resolve_runtime_endpoint", fake_resolve_runtime_endpoint)
        monkeypatch.setattr(cli, "emit", lambda envelope, json_output: calls.setdefault("envelope", envelope))
        monkeypatch.setattr("browseros_cli.driver_process.ChromeDevToolsMcpDriver.shutdown", fake_driver_shutdown)

        exit_code = cli.main(["doctor"])
        assert exit_code == 0
        assert calls.get("resolve_called") is True
        assert calls.get("driver_shutdown") is True


class TestMainWithExplicitEndpoint:
    def test_main_validates_readiness(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When --endpoint is given, main still validates endpoint readiness."""
        calls: dict[str, object] = {}

        def fake_resolve_runtime_endpoint(config, args):
            raise CLIError("No endpoint ready", code="no_ready_endpoint")

        monkeypatch.setattr(cli, "_build_parser", lambda: _parser_with_handler(_dummy_handler))
        monkeypatch.setattr(cli, "_resolve_runtime_endpoint", fake_resolve_runtime_endpoint)
        monkeypatch.setattr(cli, "emit", lambda envelope, json_output: calls.setdefault("envelope", envelope))

        exit_code = cli.main(["--endpoint", "http://127.0.0.1:9200/mcp", "doctor"])
        assert exit_code != 0
        envelope = calls["envelope"]
        assert envelope.error is not None
        assert envelope.error.code == "no_ready_endpoint"


class TestErrorEnvelopeAndCategory:
    def test_explicit_endpoint_error_has_category_in_envelope(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls: dict[str, object] = {}

        def fake_resolve_runtime_endpoint(config, args):
            raise CLIError("No endpoint ready", code="no_ready_endpoint")

        monkeypatch.setattr(cli, "_build_parser", lambda: _parser_with_handler(_dummy_handler))
        monkeypatch.setattr(cli, "_resolve_runtime_endpoint", fake_resolve_runtime_endpoint)
        monkeypatch.setattr(cli, "emit", lambda envelope, json_output: calls.setdefault("envelope", envelope))

        exit_code = cli.main(["--endpoint", "http://127.0.0.1:9200/mcp", "doctor"])
        assert exit_code != 0
        envelope = calls["envelope"]
        assert envelope.error is not None
        assert envelope.error.code == "no_ready_endpoint"
        assert envelope.error.category == "network"


class TestDriverIntegration:
    def test_handler_receives_backend_when_no_endpoint(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When no --endpoint, the config should have a backend set."""
        driver_set: list[object] = []

        def fake_handler(config, args):
            driver_set.append(config.backend)
            return HandlerResult(summary="ok", data={}, meta={})

        def fake_resolve_runtime_endpoint(config, args):
            return None, {"runtime": {"mode": "stdio"}}

        def fake_driver_ensure_ready(self):
            pass

        def fake_driver_shutdown(self):
            pass

        monkeypatch.setattr(cli, "_build_parser", lambda: _parser_with_handler(fake_handler))
        monkeypatch.setattr(cli, "_resolve_runtime_endpoint", fake_resolve_runtime_endpoint)
        monkeypatch.setattr(cli, "emit", lambda envelope, json_output: None)
        monkeypatch.setattr("browseros_cli.driver_process.ChromeDevToolsMcpDriver.ensure_ready", fake_driver_ensure_ready)
        monkeypatch.setattr("browseros_cli.driver_process.ChromeDevToolsMcpDriver.shutdown", fake_driver_shutdown)

        exit_code = cli.main(["doctor"])
        assert exit_code == 0
        assert len(driver_set) == 1
        assert driver_set[0] is not None  # backend was set on config

    def test_handler_does_not_receive_backend_when_endpoint(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When --endpoint is given, no backend driver is created."""
        driver_set: list[object] = []

        def fake_handler(config, args):
            driver_set.append(config.backend)
            return HandlerResult(summary="ok", data={}, meta={})

        def fake_resolve_runtime_endpoint(config, args):
            return "http://127.0.0.1:9200/mcp", {"runtime": {"mode": "endpoint"}}

        monkeypatch.setattr(cli, "_build_parser", lambda: _parser_with_handler(fake_handler))
        monkeypatch.setattr(cli, "_resolve_runtime_endpoint", fake_resolve_runtime_endpoint)
        monkeypatch.setattr(cli, "emit", lambda envelope, json_output: None)

        exit_code = cli.main(["--endpoint", "http://127.0.0.1:9200/mcp", "doctor"])
        assert exit_code == 0
        assert len(driver_set) == 1
        assert driver_set[0] is None  # no backend for endpoint mode
