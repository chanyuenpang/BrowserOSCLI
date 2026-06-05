from __future__ import annotations

import json
import re
from typing import Any

from .config import GlobalConfig
from .errors import CLIError
from .mcp_call import DEFAULT_ENDPOINT, call_tool, list_tools
from .types import HandlerResult
from .types_layered import ToolInfo


HIGH_LEVEL_CAPABILITIES: dict[str, dict[str, Any]] = {
    "page": {
        "default_op": "list",
        "summary": "Page command completed",
        "fallback_message": "Current backend does not expose page-level commands directly",
        "supported": {
            "list": [
                {"tool": "list_pages", "arguments": lambda _args: {}},
            ],
            "new": [
                {"tool": "new_page", "arguments": lambda args: _with_optional({}, url=getattr(args, "target", None))},
            ],
            "navigate": [
                {"tool": "navigate_page", "arguments": lambda args: _require_target(args, key="url")},
            ],
            "snapshot": [
                {"tool": "take_snapshot", "arguments": lambda _args: {}},
            ],
            "close": [
                {"tool": "close_page", "arguments": lambda args: _with_optional({}, pageIdx=getattr(args, "target", None))},
            ],
            "select": [
                {"tool": "select_page", "arguments": lambda args: _with_optional({}, pageIdx=getattr(args, "target", None))},
            ],
        },
        "alternatives": ["browseros-cli tools list", "browseros-cli call list_pages --args '{}'"],
    },
    "tab": {
        "default_op": "list",
        "summary": "Tab command completed",
        "fallback_message": "Current backend does not expose tab-level commands directly",
        "supported": {
            "list": [
                {"tool": "list_pages", "arguments": lambda _args: {}},
            ],
            "focus": [
                {"tool": "select_page", "arguments": lambda args: _require_named_arg(getattr(args, "tab_id", None), key="pageIdx", field_name="tab-id")},
            ],
            "close": [
                {"tool": "close_page", "arguments": lambda args: _require_named_arg(getattr(args, "tab_id", None), key="pageIdx", field_name="tab-id")},
            ],
        },
        "alternatives": ["browseros-cli page --op list", "browseros-cli call list_pages --args '{}'"],
    },
    "window": {
        "default_op": "list",
        "summary": "Window command handled with controlled fallback",
        "fallback_message": "Current backend focuses on page-level automation and does not expose window management tools",
        "supported": {},
        "alternatives": ["browseros-cli page --op list", "browseros-cli tools list"],
    },
    "action": {
        "default_op": "click",
        "summary": "Action command completed",
        "fallback_message": "Current backend does not expose the requested high-level action",
        "supported": {
            "click": [
                {"tool": "click", "arguments": lambda args: _action_selector_payload(args)},
            ],
            "fill": [
                {"tool": "fill", "arguments": lambda args: _fill_payload(args)},
            ],
            "snapshot": [
                {"tool": "take_snapshot", "arguments": lambda _args: {}},
            ],
            "evaluate": [
                {"tool": "evaluate_script", "arguments": lambda args: _script_payload(args)},
            ],
            "wait": [
                {"tool": "wait_for", "arguments": lambda args: _wait_payload(args)},
            ],
        },
        "alternatives": ["browseros-cli tools list", "browseros-cli call click --args '{\"selector\":\"#id\"}'"],
    },
    "history": {
        "default_op": "search",
        "summary": "History command handled with controlled fallback",
        "fallback_message": "Current backend does not expose browser history tools",
        "supported": {},
        "alternatives": ["browseros-cli tools list", "browseros-cli page --op list"],
    },
    "bookmark": {
        "default_op": "list",
        "summary": "Bookmark command handled with controlled fallback",
        "fallback_message": "Current backend does not expose bookmark tools",
        "supported": {},
        "alternatives": ["browseros-cli tools list", "browseros-cli page --op list"],
    },
}


def _spec(command: str):
    from .registry import load_registry
    from .errors import CommandNotFoundError

    spec = load_registry().get(command)
    if spec is None:
        raise CommandNotFoundError(f"Unknown command: {command}")
    return spec


def _normalize_tool_name_map(tools: list[ToolInfo]) -> dict[str, ToolInfo]:
    return {tool.name: tool for tool in tools if isinstance(tool.name, str) and tool.name}


def _available_tools(config: GlobalConfig) -> tuple[list[ToolInfo], dict[str, ToolInfo], dict[str, Any]]:
    if config.backend is not None:
        tools = config.backend.list_tools()
        return tools, _normalize_tool_name_map(tools), {"backend": "stdio", "timeout": config.timeout}

    result = list_tools(endpoint=config.endpoint, timeout=config.timeout)
    raw_tools = result.get("tools", []) if isinstance(result, dict) else []
    tools: list[ToolInfo] = []
    for item in raw_tools:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        if not isinstance(name, str) or not name:
            continue
        tools.append(
            ToolInfo(
                name=name,
                description=item.get("description") if isinstance(item.get("description"), str) else None,
                input_schema=item.get("inputSchema") if isinstance(item.get("inputSchema"), dict) else None,
            )
        )
    return tools, _normalize_tool_name_map(tools), {
        "endpoint": config.endpoint or DEFAULT_ENDPOINT,
        "timeout": config.timeout,
    }


def _invoke_tool(config: GlobalConfig, tool_name: str, arguments: dict[str, Any], *, command: str) -> HandlerResult:
    if config.backend is not None:
        result = config.backend.call_tool(name=tool_name, arguments=arguments)
        return HandlerResult(
            summary=f"{command} mapped to MCP tool '{tool_name}'",
            data={"result": result},
            meta={
                "mcp_tool": tool_name,
                "backend": "stdio",
                "timeout": config.timeout,
            },
        )

    result = call_tool(
        endpoint=config.endpoint,
        timeout=config.timeout,
        tool=tool_name,
        args=arguments,
    )
    return HandlerResult(
        summary=f"{command} mapped to MCP tool '{tool_name}'",
        data={"result": result.result},
        meta={
            "mcp_tool": tool_name,
            "endpoint": config.endpoint or DEFAULT_ENDPOINT,
            "timeout": config.timeout,
        },
    )


def _with_optional(base: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    payload = dict(base)
    for key, value in kwargs.items():
        if value is not None:
            payload[key] = value
    return payload


def _require_target(args: Any, *, key: str) -> dict[str, Any]:
    target = getattr(args, "target", None)
    if not target:
        raise CLIError(f"--target is required for this operation", code="validation_error")
    return {key: target}


def _require_named_arg(value: Any, *, key: str, field_name: str) -> dict[str, Any]:
    if value is None or value == "":
        raise CLIError(f"--{field_name} is required for this operation", code="validation_error")
    return {key: value}


def _parse_payload(raw_payload: str | None) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    if not raw_payload:
        return payload
    try:
        parsed = json.loads(raw_payload)
    except json.JSONDecodeError:
        payload["raw"] = raw_payload
        return payload
    if isinstance(parsed, dict):
        payload.update(parsed)
    else:
        payload["value"] = parsed
    return payload


def _action_selector_payload(args: Any) -> dict[str, Any]:
    payload = _parse_payload(getattr(args, "payload", None))
    selector = getattr(args, "selector", None) or payload.get("selector")
    if not selector:
        raise CLIError("--selector is required for click", code="validation_error")
    return _with_optional(payload, selector=selector)


def _fill_payload(args: Any) -> dict[str, Any]:
    payload = _parse_payload(getattr(args, "payload", None))
    selector = getattr(args, "selector", None) or payload.get("selector")
    value = payload.get("value")
    if not selector:
        raise CLIError("fill requires selector (use --selector or include selector in --payload)", code="validation_error")
    if value is None:
        raise CLIError("fill requires value in --payload JSON", code="validation_error")
    return _with_optional(payload, selector=selector)


def _script_payload(args: Any) -> dict[str, Any]:
    payload = _parse_payload(getattr(args, "payload", None))
    if "function" not in payload and "script" not in payload and "expression" not in payload:
        raise CLIError("evaluate requires script/function/expression in --payload JSON", code="validation_error")
    return payload


def _wait_payload(args: Any) -> dict[str, Any]:
    payload = _parse_payload(getattr(args, "payload", None))
    selector = getattr(args, "selector", None) or payload.get("selector")
    if selector:
        payload["selector"] = selector
    if not payload:
        raise CLIError("wait requires selector or payload arguments", code="validation_error")
    return payload


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _truncate_text(text: str, *, limit: int = 4000) -> str:
    normalized = text.strip()
    if len(normalized) <= limit:
        return normalized
    return normalized[: limit - 1].rstrip() + "…"


def _extract_text_candidates(value: Any) -> list[str]:
    candidates: list[str] = []
    seen: set[str] = set()

    def add(text: str) -> None:
        normalized = _normalize_whitespace(text)
        if not normalized:
            return
        lowered = normalized.lower()
        if lowered in {
            "no text content found",
            "no content found",
            "empty",
            "null",
            "none",
        }:
            return
        if normalized in seen:
            return
        seen.add(normalized)
        candidates.append(normalized)

    def visit(node: Any) -> None:
        if node is None:
            return
        if isinstance(node, str):
            add(node)
            return
        if isinstance(node, dict):
            preferred_keys = (
                "text",
                "markdown",
                "content",
                "value",
                "innerText",
                "visibleText",
                "snapshot",
                "html",
                "title",
                "name",
                "description",
            )
            for key in preferred_keys:
                item = node.get(key)
                if isinstance(item, str):
                    add(item)
            for item in node.values():
                visit(item)
            return
        if isinstance(node, list):
            for item in node:
                visit(item)

    visit(value)
    return candidates


def _pick_best_text(value: Any) -> str:
    candidates = _extract_text_candidates(value)
    if not candidates:
        return ""
    ranked = sorted(candidates, key=lambda item: (len(item), item.count(" ")), reverse=True)
    return ranked[0]


def _is_mcp_error_result(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    if value.get("isError") is True:
        return True
    nested_result = value.get("result")
    return isinstance(nested_result, dict) and nested_result.get("isError") is True


def _default_page_read_args(target: Any) -> dict[str, Any]:
    if target in (None, "", "active", "current"):
        return {"page": "current"}
    return {"pageIdx": target}


def _looks_like_useful_text(text: str, *, min_length: int = 80) -> bool:
    normalized = _normalize_whitespace(text)
    if len(normalized) < min_length:
        return False
    alpha_count = sum(ch.isalnum() for ch in normalized)
    return alpha_count >= max(30, min_length // 2)


def _build_read_result(*, strategy: str, content: str, raw_result: Any, attempted_tools: list[str], fallback_used: bool) -> HandlerResult:
    text = _truncate_text(content)
    summary = "Page content read successfully"
    if fallback_used:
        summary = f"Page content read successfully via {strategy}"
    return HandlerResult(
        summary=summary,
        data={
            "result": {
                "ok": True,
                "op": "read",
                "strategy": strategy,
                "content": text,
                "raw": raw_result,
                "attemptedTools": attempted_tools,
                "fallbackUsed": fallback_used,
            }
        },
        meta={
            "capability_adapter": {
                "command": "page",
                "op": "read",
                "tool": strategy,
                "status": "mapped",
            }
        },
    )


def _run_page_read(config: GlobalConfig, args: Any) -> HandlerResult:
    tools, tool_map, backend_meta = _available_tools(config)
    available_tool_names = [tool.name for tool in tools]
    attempted_tools: list[str] = []

    strategies: list[tuple[str, dict[str, Any]]] = []
    target = getattr(args, "target", None)

    if "take_enhanced_snapshot" in tool_map:
        strategies.append(("take_enhanced_snapshot", _default_page_read_args(target)))
    if "get_dom" in tool_map:
        strategies.append(("get_dom", _default_page_read_args(target)))
    if "get_page_content" in tool_map:
        strategies.append(("get_page_content", _default_page_read_args(target)))

    for tool_name, tool_args in strategies:
        attempted_tools.append(tool_name)
        result = _invoke_tool(config, tool_name, tool_args, command="page")
        raw_result = result.data.get("result") if isinstance(result.data, dict) else result.data
        if _is_mcp_error_result(raw_result):
            continue
        text = _pick_best_text(raw_result)
        if _looks_like_useful_text(text):
            built = _build_read_result(
                strategy=tool_name,
                content=text,
                raw_result=raw_result,
                attempted_tools=attempted_tools,
                fallback_used=tool_name != "take_enhanced_snapshot",
            )
            built.meta = {**backend_meta, **(built.meta or {})}
            return built

    message = "Could not extract readable page content from the current page"
    return HandlerResult(
        summary=message,
        data={
            "result": {
                "ok": False,
                "supported": bool(strategies),
                "command": "page",
                "op": "read",
                "message": message,
                "attemptedTools": attempted_tools,
                "availableTools": available_tool_names,
            }
        },
        meta={
            **backend_meta,
            "capability_adapter": {
                "command": "page",
                "op": "read",
                "status": "degraded" if strategies else "unsupported",
            },
        },
    )


def _unsupported_capability_result(
    *,
    command: str,
    op: str,
    capability: dict[str, Any],
    available_tool_names: list[str],
    backend_meta: dict[str, Any],
) -> HandlerResult:
    message = capability["fallback_message"]
    return HandlerResult(
        summary=message,
        data={
            "result": {
                "ok": False,
                "supported": False,
                "command": command,
                "op": op,
                "message": message,
                "availableTools": available_tool_names,
                "alternatives": capability.get("alternatives", []),
            }
        },
        meta={
            **backend_meta,
            "capability_adapter": {
                "command": command,
                "op": op,
                "status": "unsupported",
            },
        },
    )


def _run_high_level(config: GlobalConfig, command: str, args: Any) -> HandlerResult:
    capability = HIGH_LEVEL_CAPABILITIES[command]
    op = getattr(args, "op", None) or capability["default_op"]
    if command == "page" and op == "read":
        return _run_page_read(config, args)

    tools, tool_map, backend_meta = _available_tools(config)
    available_tool_names = [tool.name for tool in tools]

    operations = capability.get("supported", {}).get(op, [])
    for operation in operations:
        tool_name = operation["tool"]
        if tool_name not in tool_map:
            continue
        arguments = operation["arguments"](args)
        result = _invoke_tool(config, tool_name, arguments, command=command)
        result.summary = capability["summary"]
        result.meta = {
            **(result.meta or {}),
            "capability_adapter": {
                "command": command,
                "op": op,
                "tool": tool_name,
                "status": "mapped",
            },
        }
        return result

    return _unsupported_capability_result(
        command=command,
        op=op,
        capability=capability,
        available_tool_names=available_tool_names,
        backend_meta=backend_meta,
    )


def handle_doctor(config: GlobalConfig, args: Any) -> HandlerResult:
    scope = getattr(args, "scope", None) or "basic"
    try:
        tools, _tool_map, backend_meta = _available_tools(config)
        available_tool_names = [tool.name for tool in tools]
        return HandlerResult(
            summary="Doctor check completed",
            data={
                "result": {
                    "ok": True,
                    "scope": scope,
                    "cli": {"ok": True, "commandLayer": "healthy"},
                    "backend": {
                        "ok": True,
                        "handshake": "ready",
                        "toolCount": len(available_tool_names),
                        "tools": available_tool_names,
                    },
                }
            },
            meta={
                **backend_meta,
                "diagnostics": {
                    "source": "local-composed",
                    "scope": scope,
                },
            },
        )
    except Exception as exc:
        return HandlerResult(
            summary="Doctor check completed with backend degraded",
            data={
                "result": {
                    "ok": False,
                    "scope": scope,
                    "cli": {"ok": True, "commandLayer": "healthy"},
                    "backend": {
                        "ok": False,
                        "handshake": "failed",
                        "error": str(exc),
                    },
                }
            },
            meta={
                "diagnostics": {
                    "source": "local-composed",
                    "scope": scope,
                    "degraded": True,
                }
            },
        )


def handle_health(config: GlobalConfig, _args: Any) -> HandlerResult:
    try:
        tools, _tool_map, backend_meta = _available_tools(config)
        return HandlerResult(
            summary="Health check completed",
            data={
                "result": {
                    "ok": True,
                    "status": "healthy",
                    "backend": {
                        "reachable": True,
                        "toolCount": len(tools),
                    },
                }
            },
            meta={
                **backend_meta,
                "health": {"source": "local-composed"},
            },
        )
    except Exception as exc:
        return HandlerResult(
            summary="Health check completed with backend unavailable",
            data={
                "result": {
                    "ok": False,
                    "status": "degraded",
                    "backend": {
                        "reachable": False,
                        "error": str(exc),
                    },
                }
            },
            meta={
                "health": {"source": "local-composed", "degraded": True},
            },
        )


def handle_ping(config: GlobalConfig, _args: Any) -> HandlerResult:
    try:
        tools, _tool_map, backend_meta = _available_tools(config)
        return HandlerResult(
            summary="Ping completed",
            data={
                "result": {
                    "ok": True,
                    "pong": True,
                    "backend": {
                        "ready": True,
                        "toolCount": len(tools),
                    },
                }
            },
            meta={
                **backend_meta,
                "ping": {"source": "local-composed"},
            },
        )
    except Exception as exc:
        return HandlerResult(
            summary="Ping completed with backend unavailable",
            data={
                "result": {
                    "ok": False,
                    "pong": False,
                    "backend": {
                        "ready": False,
                        "error": str(exc),
                    },
                }
            },
            meta={
                "ping": {"source": "local-composed", "degraded": True},
            },
        )


def handle_page(config: GlobalConfig, args: Any) -> HandlerResult:
    return _run_high_level(config, "page", args)


def handle_tab(config: GlobalConfig, args: Any) -> HandlerResult:
    return _run_high_level(config, "tab", args)


def handle_window(config: GlobalConfig, args: Any) -> HandlerResult:
    return _run_high_level(config, "window", args)


def handle_action(config: GlobalConfig, args: Any) -> HandlerResult:
    return _run_high_level(config, "action", args)


def handle_history(config: GlobalConfig, args: Any) -> HandlerResult:
    return _run_high_level(config, "history", args)


def handle_bookmark(config: GlobalConfig, args: Any) -> HandlerResult:
    return _run_high_level(config, "bookmark", args)
