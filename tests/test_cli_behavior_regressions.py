from __future__ import annotations

import argparse

from browseros_cli import cli
from browseros_cli.config import GlobalConfig
from browseros_cli.types_layered import ToolInfo


class _FakeTool:
    def __init__(self, name: str) -> None:
        self.name = name
        self.description = "desc"
        self.input_schema = {"type": "object"}


class _FakeBackend:
    def list_tools(self):
        return [_FakeTool("system.health")]


def test_call_json_uses_envelope(monkeypatch):
    captured: dict[str, object] = {}

    monkeypatch.setattr(cli, "_resolve_runtime_endpoint", lambda config, args: ("http://127.0.0.1:9001/mcp", {"runtime": {"mode": "endpoint"}}))
    monkeypatch.setattr(cli, "call_tool", lambda endpoint, timeout, tool, args: type("R", (), {"result": {"ok": True}})())
    monkeypatch.setattr(cli, "emit", lambda envelope, json_output: captured.setdefault("envelope", envelope))

    exit_code = cli.main(["--json", "call", "system.health", "--args", "{}"])
    assert exit_code == 0
    envelope = captured["envelope"]
    assert envelope.command == "call"
    assert envelope.ok is True
    assert envelope.data["result"]["tool"] == "system.health"


def test_tools_list_command_field_in_stdio_mode() -> None:
    config = GlobalConfig(json_output=False, endpoint=None, timeout=30.0, verbose=False, debug=False)
    config.backend = _FakeBackend()

    result = cli._handle_tools_list(config, argparse.Namespace())
    tools = result.data["result"]["tools"]
    assert tools[0]["command"] == "browseros-cli tools list"


def test_tools_list_command_field_in_endpoint_mode(monkeypatch) -> None:
    config = GlobalConfig(json_output=False, endpoint="http://127.0.0.1:9001/mcp", timeout=30.0, verbose=False, debug=False)

    monkeypatch.setattr(cli, "list_tools", lambda endpoint, timeout: {"tools": [{"name": "system.health", "description": "desc", "inputSchema": {"type": "object"}}]})

    result = cli._handle_tools_list(config, argparse.Namespace())
    tools = result.data["result"]["tools"]
    assert tools[0]["command"] == "browseros-cli tools list"


def test_help_exposes_registry_declared_common_args() -> None:
    parser = cli._build_parser()

    doctor = parser._subparsers._group_actions[0].choices["doctor"]
    page = parser._subparsers._group_actions[0].choices["page"]
    tab = parser._subparsers._group_actions[0].choices["tab"]
    window = parser._subparsers._group_actions[0].choices["window"]
    action = parser._subparsers._group_actions[0].choices["action"]
    history = parser._subparsers._group_actions[0].choices["history"]
    bookmark = parser._subparsers._group_actions[0].choices["bookmark"]

    doctor_help = doctor.format_help()
    page_help = page.format_help()
    tab_help = tab.format_help()
    window_help = window.format_help()
    action_help = action.format_help()
    history_help = history.format_help()
    bookmark_help = bookmark.format_help()

    assert "--scope" in doctor_help
    assert "--op" in page_help and "--target" in page_help
    assert "{list,navigate,read}" in page_help or "list, navigate, read" in page_help
    assert "--op" in tab_help and "--tab-id" in tab_help
    assert "--op" in window_help and "--window-id" in window_help
    assert "--op" in action_help and "--payload" in action_help and "--selector" in action_help
    assert "--op" in history_help and "--query" in history_help
    assert "--op" in bookmark_help and "--url" in bookmark_help


def test_main_doctor_scope_reports_local_composed_diagnostics(monkeypatch) -> None:
    captured: dict[str, object] = {}

    monkeypatch.setattr(cli, "_resolve_runtime_endpoint", lambda config, args: ("http://127.0.0.1:9001/mcp", {"runtime": {"mode": "endpoint"}}))
    monkeypatch.setattr(
        "browseros_cli.commands._available_tools",
        lambda config: (
            [ToolInfo(name="list_pages", description="desc", input_schema={"type": "object"})],
            {"list_pages": ToolInfo(name="list_pages", description="desc", input_schema={"type": "object"})},
            {"endpoint": config.endpoint, "timeout": config.timeout},
        ),
    )
    monkeypatch.setattr(cli, "emit", lambda envelope, json_output: captured.setdefault("envelope", envelope))

    exit_code = cli.main(["doctor", "--scope", "basic"])

    assert exit_code == 0
    envelope = captured["envelope"]
    assert envelope.data["result"]["ok"] is True
    assert envelope.data["result"]["scope"] == "basic"
    assert envelope.data["result"]["backend"]["toolCount"] == 1
    assert envelope.meta["diagnostics"]["source"] == "local-composed"


def test_main_action_selector_payload_maps_via_capability_layer(monkeypatch) -> None:
    captured: dict[str, object] = {}

    monkeypatch.setattr(cli, "_resolve_runtime_endpoint", lambda config, args: ("http://127.0.0.1:9001/mcp", {"runtime": {"mode": "endpoint"}}))
    monkeypatch.setattr(
        "browseros_cli.commands.list_tools",
        lambda endpoint, timeout: {"tools": [{"name": "click", "description": "desc", "inputSchema": {"type": "object"}}]},
    )

    def fake_call_tool(endpoint, timeout, tool, args):
        captured["tool"] = tool
        captured["args"] = args
        return type("R", (), {"result": {"ok": True}})()

    monkeypatch.setattr("browseros_cli.commands.call_tool", fake_call_tool)
    monkeypatch.setattr(cli, "emit", lambda envelope, json_output: None)

    exit_code = cli.main(["action", "--op", "click", "--selector", "#x"])

    assert exit_code == 0
    assert captured["tool"] == "click"
    assert captured["args"] == {"selector": "#x"}


def test_main_history_query_returns_controlled_unsupported_result(monkeypatch) -> None:
    captured: dict[str, object] = {}

    monkeypatch.setattr(cli, "_resolve_runtime_endpoint", lambda config, args: ("http://127.0.0.1:9001/mcp", {"runtime": {"mode": "endpoint"}}))
    monkeypatch.setattr("browseros_cli.commands.list_tools", lambda endpoint, timeout: {"tools": []})
    monkeypatch.setattr(cli, "emit", lambda envelope, json_output: captured.setdefault("envelope", envelope))

    exit_code = cli.main(["history", "--op", "search", "--query", "demo"])

    assert exit_code == 0
    envelope = captured["envelope"]
    assert envelope.data["result"]["ok"] is False
    assert envelope.data["result"]["supported"] is False
    assert envelope.data["result"]["op"] == "search"


def test_main_page_params_payload_maps_to_list_pages(monkeypatch) -> None:
    captured: dict[str, object] = {}

    monkeypatch.setattr(cli, "_resolve_runtime_endpoint", lambda config, args: ("http://127.0.0.1:9001/mcp", {"runtime": {"mode": "endpoint"}}))
    monkeypatch.setattr(
        "browseros_cli.commands.list_tools",
        lambda endpoint, timeout: {"tools": [{"name": "list_pages", "description": "desc", "inputSchema": {"type": "object"}}]},
    )

    def fake_call_tool(endpoint, timeout, tool, args):
        captured["tool"] = tool
        captured["args"] = args
        return type("R", (), {"result": {"ok": True}})()

    monkeypatch.setattr("browseros_cli.commands.call_tool", fake_call_tool)
    monkeypatch.setattr(cli, "emit", lambda envelope, json_output: None)

    exit_code = cli.main(["page", "--op", "list", "--target", "active"])

    assert exit_code == 0
    assert captured["tool"] == "list_pages"
    assert captured["args"] == {}


def test_main_tab_params_payload_maps_to_list_pages(monkeypatch) -> None:
    captured: dict[str, object] = {}

    monkeypatch.setattr(cli, "_resolve_runtime_endpoint", lambda config, args: ("http://127.0.0.1:9001/mcp", {"runtime": {"mode": "endpoint"}}))
    monkeypatch.setattr(
        "browseros_cli.commands.list_tools",
        lambda endpoint, timeout: {"tools": [{"name": "list_pages", "description": "desc", "inputSchema": {"type": "object"}}]},
    )

    def fake_call_tool(endpoint, timeout, tool, args):
        captured["tool"] = tool
        captured["args"] = args
        return type("R", (), {"result": {"ok": True}})()

    monkeypatch.setattr("browseros_cli.commands.call_tool", fake_call_tool)
    monkeypatch.setattr(cli, "emit", lambda envelope, json_output: None)

    exit_code = cli.main(["tab", "--op", "list", "--tab-id", "tab-1"])

    assert exit_code == 0
    assert captured["tool"] == "list_pages"
    assert captured["args"] == {}
