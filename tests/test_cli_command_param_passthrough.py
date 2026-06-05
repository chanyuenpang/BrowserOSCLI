from __future__ import annotations

import argparse

from browseros_cli import commands
from browseros_cli.config import GlobalConfig
from browseros_cli.types import HandlerResult


def _config() -> GlobalConfig:
    return GlobalConfig(json_output=False, endpoint="http://127.0.0.1:9001/mcp", timeout=30.0, verbose=False, debug=False)


def test_doctor_scope_is_reflected_in_local_diagnostics(monkeypatch):
    monkeypatch.setattr(
        commands,
        "_available_tools",
        lambda config: ([], {}, {"endpoint": config.endpoint, "timeout": config.timeout}),
    )

    result = commands.handle_doctor(_config(), argparse.Namespace(scope="basic"))

    assert result.data["result"]["scope"] == "basic"
    assert result.meta["diagnostics"]["source"] == "local-composed"


def test_page_op_list_maps_to_list_pages(monkeypatch):
    captured = {}

    monkeypatch.setattr(
        commands,
        "_available_tools",
        lambda config: (
            [commands.ToolInfo(name="list_pages", description="desc", input_schema={"type": "object"})],
            {"list_pages": commands.ToolInfo(name="list_pages", description="desc", input_schema={"type": "object"})},
            {"endpoint": config.endpoint, "timeout": config.timeout},
        ),
    )
    monkeypatch.setattr(
        commands,
        "_invoke_tool",
        lambda c, tool, args, command: (
            captured.setdefault("v", (tool, args, command)),
            HandlerResult(summary="ok", data={"result": {}}, meta={}),
        )[1],
    )

    commands.handle_page(_config(), argparse.Namespace(op="list", target="demo"))

    tool, args, command = captured["v"]
    assert tool == "list_pages"
    assert args == {}
    assert command == "page"


def test_tab_op_list_maps_to_list_pages(monkeypatch):
    captured = {}

    monkeypatch.setattr(
        commands,
        "_available_tools",
        lambda config: (
            [commands.ToolInfo(name="list_pages", description="desc", input_schema={"type": "object"})],
            {"list_pages": commands.ToolInfo(name="list_pages", description="desc", input_schema={"type": "object"})},
            {"endpoint": config.endpoint, "timeout": config.timeout},
        ),
    )
    monkeypatch.setattr(
        commands,
        "_invoke_tool",
        lambda c, tool, args, command: (
            captured.setdefault("v", (tool, args, command)),
            HandlerResult(summary="ok", data={"result": {}}, meta={}),
        )[1],
    )

    commands.handle_tab(_config(), argparse.Namespace(op="list", tab_id="123"))

    tool, args, command = captured["v"]
    assert tool == "list_pages"
    assert args == {}
    assert command == "tab"


def test_window_unsupported_op_returns_controlled_result(monkeypatch):
    monkeypatch.setattr(commands, "_available_tools", lambda config: ([], {}, {"endpoint": config.endpoint, "timeout": config.timeout}))

    result = commands.handle_window(_config(), argparse.Namespace(op="list", window_id="123"))

    assert result.data["result"]["supported"] is False
    assert result.data["result"]["command"] == "window"
    assert result.meta["capability_adapter"]["status"] == "unsupported"


def test_page_read_prefers_enhanced_snapshot_over_empty_page_content(monkeypatch):
    def fake_available_tools(config):
        tools = [
            commands.ToolInfo(name="take_enhanced_snapshot", description="desc", input_schema={"type": "object"}),
            commands.ToolInfo(name="get_dom", description="desc", input_schema={"type": "object"}),
            commands.ToolInfo(name="get_page_content", description="desc", input_schema={"type": "object"}),
        ]
        return tools, {tool.name: tool for tool in tools}, {"endpoint": config.endpoint, "timeout": config.timeout}

    captured: list[tuple[str, dict[str, object]]] = []

    def fake_invoke(_config, tool, args, command):
        captured.append((tool, args))
        payload = {"snapshot": "TechCrunch article body with enough readable text for the CLI to prefer snapshot output over empty content results."}
        return HandlerResult(summary="ok", data={"result": payload}, meta={})

    monkeypatch.setattr(commands, "_available_tools", fake_available_tools)
    monkeypatch.setattr(commands, "_invoke_tool", fake_invoke)

    result = commands.handle_page(_config(), argparse.Namespace(op="read", target="active"))

    assert captured == [("take_enhanced_snapshot", {"page": "current"})]
    assert result.data["result"]["strategy"] == "take_enhanced_snapshot"
    assert "TechCrunch article body" in result.data["result"]["content"]


def test_page_read_without_target_defaults_to_current_page(monkeypatch):
    def fake_available_tools(config):
        tools = [
            commands.ToolInfo(name="take_enhanced_snapshot", description="desc", input_schema={"type": "object"}),
        ]
        return tools, {tool.name: tool for tool in tools}, {"endpoint": config.endpoint, "timeout": config.timeout}

    captured: list[tuple[str, dict[str, object]]] = []

    def fake_invoke(_config, tool, args, command):
        captured.append((tool, args))
        return HandlerResult(
            summary="ok",
            data={"result": {"snapshot": "Readable current-page content that proves the default page resolver passed a real current-page argument through."}},
            meta={},
        )

    monkeypatch.setattr(commands, "_available_tools", fake_available_tools)
    monkeypatch.setattr(commands, "_invoke_tool", fake_invoke)

    result = commands.handle_page(_config(), argparse.Namespace(op="read", target=None))

    assert captured == [("take_enhanced_snapshot", {"page": "current"})]
    assert result.data["result"]["strategy"] == "take_enhanced_snapshot"


def test_page_read_falls_back_to_dom_when_snapshot_is_empty(monkeypatch):
    def fake_available_tools(config):
        tools = [
            commands.ToolInfo(name="take_enhanced_snapshot", description="desc", input_schema={"type": "object"}),
            commands.ToolInfo(name="get_dom", description="desc", input_schema={"type": "object"}),
            commands.ToolInfo(name="get_page_content", description="desc", input_schema={"type": "object"}),
        ]
        return tools, {tool.name: tool for tool in tools}, {"endpoint": config.endpoint, "timeout": config.timeout}

    responses = {
        "take_enhanced_snapshot": {"snapshot": "No text content found"},
        "get_dom": {"html": "<article>Readable fallback content from DOM extraction with enough length to be treated as useful text by the CLI.</article>"},
    }
    captured: list[str] = []

    def fake_invoke(_config, tool, args, command):
        captured.append(tool)
        return HandlerResult(summary="ok", data={"result": responses[tool]}, meta={})

    monkeypatch.setattr(commands, "_available_tools", fake_available_tools)
    monkeypatch.setattr(commands, "_invoke_tool", fake_invoke)

    result = commands.handle_page(_config(), argparse.Namespace(op="read", target=None))

    assert captured == ["take_enhanced_snapshot", "get_dom"]
    assert result.data["result"]["strategy"] == "get_dom"
    assert result.data["result"]["fallbackUsed"] is True


def test_page_read_ignores_mcp_error_results(monkeypatch):
    def fake_available_tools(config):
        tools = [
            commands.ToolInfo(name="take_enhanced_snapshot", description="desc", input_schema={"type": "object"}),
            commands.ToolInfo(name="get_dom", description="desc", input_schema={"type": "object"}),
        ]
        return tools, {tool.name: tool for tool in tools}, {"endpoint": config.endpoint, "timeout": config.timeout}

    responses = {
        "take_enhanced_snapshot": {"isError": True, "content": [{"type": "text", "text": "Error executing tool take_enhanced_snapshot: missing required argument: page"}]},
        "get_dom": {"html": "<article>Readable fallback content from DOM extraction after MCP error is skipped instead of being misreported as success.</article>"},
    }
    captured: list[str] = []

    def fake_invoke(_config, tool, args, command):
        captured.append(tool)
        return HandlerResult(summary="ok", data={"result": responses[tool]}, meta={})

    monkeypatch.setattr(commands, "_available_tools", fake_available_tools)
    monkeypatch.setattr(commands, "_invoke_tool", fake_invoke)

    result = commands.handle_page(_config(), argparse.Namespace(op="read", target=None))

    assert captured == ["take_enhanced_snapshot", "get_dom"]
    assert result.data["result"]["strategy"] == "get_dom"
    assert "missing required argument: page" not in result.data["result"]["content"]


def test_page_read_uses_page_content_only_as_last_resort(monkeypatch):
    def fake_available_tools(config):
        tools = [
            commands.ToolInfo(name="take_enhanced_snapshot", description="desc", input_schema={"type": "object"}),
            commands.ToolInfo(name="get_dom", description="desc", input_schema={"type": "object"}),
            commands.ToolInfo(name="get_page_content", description="desc", input_schema={"type": "object"}),
        ]
        return tools, {tool.name: tool for tool in tools}, {"endpoint": config.endpoint, "timeout": config.timeout}

    responses = {
        "take_enhanced_snapshot": {"snapshot": ""},
        "get_dom": {"html": "<div></div>"},
        "get_page_content": {"content": "Late fallback readable text from page content extraction that should still rescue the CLI output when earlier strategies are weak."},
    }
    captured: list[str] = []

    def fake_invoke(_config, tool, args, command):
        captured.append(tool)
        return HandlerResult(summary="ok", data={"result": responses[tool]}, meta={})

    monkeypatch.setattr(commands, "_available_tools", fake_available_tools)
    monkeypatch.setattr(commands, "_invoke_tool", fake_invoke)

    result = commands.handle_page(_config(), argparse.Namespace(op="read", target=None))

    assert captured == ["take_enhanced_snapshot", "get_dom", "get_page_content"]
    assert result.data["result"]["strategy"] == "get_page_content"
    assert result.data["result"]["fallbackUsed"] is True


def test_action_selector_maps_to_click_payload(monkeypatch):
    captured = {}

    monkeypatch.setattr(
        commands,
        "_available_tools",
        lambda config: (
            [commands.ToolInfo(name="click", description="desc", input_schema={"type": "object"})],
            {"click": commands.ToolInfo(name="click", description="desc", input_schema={"type": "object"})},
            {"endpoint": config.endpoint, "timeout": config.timeout},
        ),
    )
    monkeypatch.setattr(
        commands,
        "_invoke_tool",
        lambda c, tool, args, command: (
            captured.setdefault("v", (tool, args, command)),
            HandlerResult(summary="ok", data={"result": {}}, meta={}),
        )[1],
    )

    commands.handle_action(_config(), argparse.Namespace(op="click", selector="#x", payload=None))

    tool, args, command = captured["v"]
    assert tool == "click"
    assert args == {"selector": "#x"}
    assert command == "action"


def test_action_payload_json_compat_path(monkeypatch):
    captured = {}

    monkeypatch.setattr(
        commands,
        "_available_tools",
        lambda config: (
            [commands.ToolInfo(name="click", description="desc", input_schema={"type": "object"})],
            {"click": commands.ToolInfo(name="click", description="desc", input_schema={"type": "object"})},
            {"endpoint": config.endpoint, "timeout": config.timeout},
        ),
    )
    monkeypatch.setattr(
        commands,
        "_invoke_tool",
        lambda c, tool, args, command: (
            captured.setdefault("v", (tool, args, command)),
            HandlerResult(summary="ok", data={"result": {}}, meta={}),
        )[1],
    )

    commands.handle_action(_config(), argparse.Namespace(op="click", selector="#x", payload='{"k":"v"}'))

    tool, args, command = captured["v"]
    assert tool == "click"
    assert command == "action"
    assert args["k"] == "v"
    assert args["selector"] == "#x"


def test_history_search_returns_controlled_unsupported_result(monkeypatch):
    monkeypatch.setattr(commands, "_available_tools", lambda config: ([], {}, {"endpoint": config.endpoint, "timeout": config.timeout}))

    result = commands.handle_history(_config(), argparse.Namespace(op="search", query="demo"))

    assert result.data["result"]["supported"] is False
    assert result.data["result"]["op"] == "search"
    assert result.meta["capability_adapter"]["command"] == "history"


def test_bookmark_list_returns_controlled_unsupported_result(monkeypatch):
    monkeypatch.setattr(commands, "_available_tools", lambda config: ([], {}, {"endpoint": config.endpoint, "timeout": config.timeout}))

    result = commands.handle_bookmark(_config(), argparse.Namespace(op="list", url="https://example.com"))

    assert result.data["result"]["supported"] is False
    assert result.data["result"]["command"] == "bookmark"
    assert result.meta["capability_adapter"]["status"] == "unsupported"
