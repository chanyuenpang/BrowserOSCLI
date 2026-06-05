"""CLI parser, routing skeleton, and execution flow."""

from __future__ import annotations

import argparse
import json
from typing import Callable

from .commands import (
    handle_action,
    handle_bookmark,
    handle_doctor,
    handle_health,
    handle_history,
    handle_page,
    handle_ping,
    handle_tab,
    handle_window,
)
from .config import GlobalConfig
from .driver_types import DriverOptions
from .endpoint_resolver import EndpointSelectionPolicy, resolve_endpoint
from .mcp_call import DEFAULT_ENDPOINT
from .errors import (
    CLIError,
    CommandNotFoundError,
    ErrorPayload,
    ValidationError,
    category_for,
    to_exit_code,
    wrap_exception,
)
from .logging import setup_logging
from .mcp_call import call_tool, list_tools
from .output import OutputEnvelope, emit
from .registry import RegistryError, load_registry
from .types import HandlerResult


Handler = Callable[[GlobalConfig, argparse.Namespace], HandlerResult]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="browseros-cli",
        description="BrowserOS CLI for webpage testing, page reading, interaction checks, and BrowserOS diagnostics",
    )
    parser.add_argument("--json", action="store_true", dest="json_output", help="Use JSON output")
    parser.add_argument("--endpoint", type=str, default=None, help="BrowserOS service entry (normally auto-discovered)")
    parser.add_argument("--timeout", type=float, default=30.0, help="Request timeout in seconds")
    parser.add_argument("--verbose", action="store_true", help="Enable verbose output")
    parser.add_argument("--debug", action="store_true", dest="debug", help="Enable debug-level logging to stderr")

    registry = load_registry()
    subparsers = parser.add_subparsers(dest="command")

    for cmd in registry.commands.values():
        sub = subparsers.add_parser(cmd.name, help=cmd.summary)
        if cmd.name == "call":
            sub.add_argument("tool", type=str, help="Target BrowserOS tool name")
            sub.add_argument("--args", type=str, default="{}", help="JSON object arguments")
            sub.set_defaults(handler=_handle_call)
        elif cmd.name == "tools":
            tools_sub = sub.add_subparsers(dest="tools_command")
            tools_list = tools_sub.add_parser("list", help="List BrowserOS tools for page reading and interaction workflows")
            tools_list.set_defaults(handler=_handle_tools_list)
        elif cmd.name == "doctor":
            sub.add_argument("--scope", type=str, default=None, help="Optional diagnosis scope for BrowserOS CLI readiness")
            sub.set_defaults(handler=handle_doctor)
        elif cmd.name == "health":
            sub.set_defaults(handler=handle_health)
        elif cmd.name == "ping":
            sub.set_defaults(handler=handle_ping)
        elif cmd.name == "page":
            sub.add_argument(
                "--op",
                type=str,
                choices=["list", "navigate", "read"],
                default=None,
                help="Page operation name. Use 'read' first for webpage testing and observation",
            )
            sub.add_argument("--target", type=str, default=None, help="Target page selector, URL, or page identifier")
            sub.set_defaults(handler=handle_page)
        elif cmd.name == "tab":
            sub.add_argument("--op", type=str, default=None, help="Tab operation name")
            sub.add_argument("--tab-id", dest="tab_id", type=str, default=None, help="Tab identifier")
            sub.set_defaults(handler=handle_tab)
        elif cmd.name == "window":
            sub.add_argument("--op", type=str, default=None, help="Window operation name")
            sub.add_argument("--window-id", dest="window_id", type=str, default=None, help="Window identifier")
            sub.set_defaults(handler=handle_window)
        elif cmd.name == "action":
            sub.add_argument("--op", type=str, default=None, help="Action operation name")
            sub.add_argument("--payload", type=str, default=None, help="Action payload (JSON string)")
            sub.add_argument("--selector", type=str, default=None, help="Target selector for click action")
            sub.set_defaults(handler=handle_action)
        elif cmd.name == "history":
            sub.add_argument("--op", type=str, default=None, help="History operation name")
            sub.add_argument("--query", type=str, default=None, help="Search query for history")
            sub.set_defaults(handler=handle_history)
        elif cmd.name == "bookmark":
            sub.add_argument("--op", type=str, default=None, help="Bookmark operation name")
            sub.add_argument("--url", type=str, default=None, help="URL associated with bookmark operation")
            sub.set_defaults(handler=handle_bookmark)
        else:
            sub.set_defaults(handler=_handle_stub)

    return parser


def _browseros_compat_stdio_driver_options(timeout: float) -> DriverOptions:
    """Internal stdio driver options for explicit debug/runtime use."""
    return DriverOptions(
        command="npx",
        args=["-y", "chrome-devtools-mcp@latest"],
        timeout=timeout,
        backend_name="chrome-devtools-mcp-compat",
    )


def _build_config(args: argparse.Namespace) -> GlobalConfig:
    return GlobalConfig(
        json_output=args.json_output,
        endpoint=args.endpoint,
        timeout=args.timeout,
        verbose=args.verbose,
        debug=args.debug,
    )


def _handle_stub(config: GlobalConfig, args: argparse.Namespace) -> HandlerResult:
    registry = load_registry()
    command = args.command
    spec = registry.get(command)
    if spec is None:
        raise CommandNotFoundError(f"Unknown command: {command}")

    return HandlerResult(
        summary=f"'{command}' is registered but not implemented yet",
        data={"status": "registered"},
        meta={
            "mcp_tool": spec.mcp_tool,
            "params": [
                {
                    "name": p.name,
                    "type": p.type,
                    "required": p.required,
                    "description": p.description,
                }
                for p in spec.params
            ],
            "endpoint": config.endpoint,
            "timeout": config.timeout,
            "verbose": config.verbose,
        },
    )


def _handle_tools_list(config: GlobalConfig, _args: argparse.Namespace) -> HandlerResult:
    if config.backend is not None:
        tools = config.backend.list_tools()
        result_data = {
            "tools": [
                {
                    "name": t.name,
                    "description": t.description,
                    "inputSchema": t.input_schema,
                    "command": "browseros-cli tools list",
                }
                for t in tools
            ]
        }
        return HandlerResult(
            summary="MCP tools listed successfully",
            data={"result": result_data},
            meta={
                "mcp_method": "tools/list",
                "backend": "stdio",
                "timeout": config.timeout,
            },
        )

    result = list_tools(endpoint=config.endpoint, timeout=config.timeout)

    if isinstance(result, dict) and isinstance(result.get("tools"), list):
        normalized_tools = []
        for item in result["tools"]:
            if isinstance(item, dict):
                normalized = dict(item)
                normalized.setdefault("command", "browseros-cli tools list")
                normalized_tools.append(normalized)
            else:
                normalized_tools.append(item)
        result = {**result, "tools": normalized_tools}

    return HandlerResult(
        summary="MCP tools listed successfully",
        data={"result": result},
        meta={
            "mcp_method": "tools/list",
            "endpoint": config.endpoint or DEFAULT_ENDPOINT,
            "timeout": config.timeout,
        },
    )


def _handle_call(config: GlobalConfig, args: argparse.Namespace) -> HandlerResult:
    registry = load_registry()
    call_spec = registry.get("call")
    if call_spec is None:
        raise CommandNotFoundError("'call' command is not declared in registry")

    tool_name = (args.tool or "").strip()
    if not tool_name:
        raise ValidationError("tool is required")

    parsed_args: dict
    try:
        parsed = json.loads(args.args)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"--args must be valid JSON object: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValidationError("--args must be a JSON object")
    parsed_args = parsed

    if config.backend is not None:
        result_data = config.backend.call_tool(name=tool_name, arguments=parsed_args)
        return HandlerResult(
            summary=f"MCP tool '{tool_name}' called successfully",
            data={"result": {"tool": tool_name, "result": result_data}},
            meta={
                "mcp_method": call_spec.mcp_tool,
                "backend": "stdio",
                "timeout": config.timeout,
            },
        )

    result = call_tool(
        endpoint=config.endpoint,
        timeout=config.timeout,
        tool=tool_name,
        args=parsed_args,
    )

    return HandlerResult(
        summary=f"MCP tool '{tool_name}' called successfully",
        data={"result": {"tool": tool_name, "result": result.result}},
        meta={
            "mcp_method": call_spec.mcp_tool,
            "endpoint": config.endpoint or DEFAULT_ENDPOINT,
            "timeout": config.timeout,
        },
    )


def _resolve_runtime_endpoint(config: GlobalConfig, args: argparse.Namespace) -> tuple[str | None, dict]:
    explicit_endpoint = (config.endpoint or "").strip() or None

    if explicit_endpoint is None:
        selection = resolve_endpoint(
            explicit_endpoint=None,
            candidates=[
                DEFAULT_ENDPOINT,
                "http://127.0.0.1:9200/mcp",
                "http://127.0.0.1:9001/mcp",
            ],
            probe_results=None,
            policy=EndpointSelectionPolicy(timeout=config.timeout),
        )

        if selection.ok and selection.endpoint:
            return selection.endpoint, {
                "runtime": {
                    "mode": "endpoint",
                    "explicit_endpoint": False,
                },
                "endpoint_resolution": {
                    "selected": selection.endpoint,
                    "reason": selection.reason,
                    "decision_trace": selection.decision_trace,
                    "checked": [item.to_dict() for item in selection.checked],
                    "explicit": False,
                    "discovery": {
                        "explicit_endpoint": False,
                        "auto_discovery": True,
                        "probe_count": 0,
                    },
                },
            }

        return None, {
            "runtime": {
                "mode": "compat_stdio_fallback",
                "explicit_endpoint": False,
            },
            "endpoint_resolution": {
                "selected": None,
                "reason": selection.reason,
                "decision_trace": selection.decision_trace,
                "checked": [item.to_dict() for item in selection.checked],
                "explicit": False,
                "discovery": {
                    "explicit_endpoint": False,
                    "auto_discovery": True,
                    "probe_count": 0,
                },
                "fallback": "chrome-devtools-mcp-compat",
            },
        }

    policy = EndpointSelectionPolicy(timeout=config.timeout)
    discovery_meta: dict = {
        "explicit_endpoint": explicit_endpoint,
        "auto_discovery": False,
    }

    selection = resolve_endpoint(
        explicit_endpoint=explicit_endpoint,
        candidates=[],
        probe_results=None,
        policy=policy,
    )

    if not selection.ok or not selection.endpoint:
        failure = selection.failure
        code = failure.code if failure else "network_error"
        message = failure.message if failure else "Endpoint resolution failed"
        hint: str | None = None
        error_details: dict | None = None
        error_category = category_for(code)
        if failure and failure.checked:
            checked_list = [f"{r.endpoint} ({'ready' if r.ready else 'not ready: ' + (r.reason or 'unknown')})" for r in failure.checked]
            hint = f"Checked endpoints: {'; '.join(checked_list)}. Run 'browseros-cli doctor' to diagnose."
            error_details = {
                "checked": [r.to_dict() for r in failure.checked],
                "decision_trace": list(failure.decision_trace),
                "explicit_endpoint": failure.explicit_endpoint,
                "category": error_category,
            }
        raise CLIError(
            message,
            code=code,
            hint=hint,
            details=error_details,
        ) from None

    meta = {
        "runtime": {
            "mode": "endpoint",
            "explicit_endpoint": True,
        },
        "endpoint_resolution": {
            "selected": selection.endpoint,
            "reason": selection.reason,
            "decision_trace": selection.decision_trace,
            "checked": [item.to_dict() for item in selection.checked],
            "explicit": True,
            "discovery": {
                **discovery_meta,
                "probe_count": 0,
            },
        },
    }
    return selection.endpoint, meta


def _route(args: argparse.Namespace) -> tuple[str, Handler]:
    command = args.command or ""
    handler = getattr(args, "handler", None)
    if handler is None:
        raise CommandNotFoundError("No command selected. Use --help to see available commands.")
    return command, handler


def main(argv: list[str] | None = None) -> int:
    try:
        parser = _build_parser()
    except RegistryError as exc:
        envelope = OutputEnvelope(
            ok=False,
            command="registry",
            summary="Registry load failed",
            data=None,
            meta=exc.details,
            error=ErrorPayload(code=exc.code, message=exc.message, category=category_for(exc.code)),
        )
        emit(envelope, json_output=False)
        return to_exit_code("config_invalid")

    args = parser.parse_args(argv)
    config = _build_config(args)

    # Configure logging before any work starts
    setup_logging(debug=config.debug)

    driver = None
    try:
        command, handler = _route(args)
        resolved_endpoint, resolution_meta = _resolve_runtime_endpoint(config, args)
        config.endpoint = resolved_endpoint

        if resolved_endpoint is None:
            from .driver_process import ChromeDevToolsMcpDriver

            driver = ChromeDevToolsMcpDriver(_browseros_compat_stdio_driver_options(config.timeout))
            config.backend = driver

        result = handler(config, args)
        merged_meta = {**resolution_meta, **(result.meta or {})}
        envelope = OutputEnvelope(
            ok=True,
            command=command,
            summary=result.summary,
            data=result.data,
            meta=merged_meta,
            error=None,
        )
        emit(envelope, json_output=config.json_output)
        return 0
    except Exception as exc:  # pragma: no cover
        command_name: str = getattr(args, "command", "") or "unknown"

        # Resolve tool name context for richer diagnostics
        tool_name: str | None = getattr(args, "tool", None)
        if tool_name is not None and not isinstance(tool_name, str):
            tool_name = None

        wrapped = wrap_exception(exc, command=command_name, tool=tool_name)
        code = wrapped.code

        envelope = OutputEnvelope(
            ok=False,
            command=command_name,
            summary="Command failed",
            data=None,
            meta={},
            error=ErrorPayload(
                code=code,
                message=wrapped.message,
                category=getattr(wrapped, "category", None) or category_for(code),
                tool=tool_name,
                hint=wrapped.hint,
                details=wrapped.details,
            ),
        )
        emit(envelope, json_output=config.json_output)
        return to_exit_code(code)
    finally:
        if driver is not None:
            try:
                driver.shutdown()
            except Exception:
                pass  # best-effort cleanup
