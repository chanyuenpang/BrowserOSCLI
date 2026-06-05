"""Static command registry loading and validation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


class RegistryError(Exception):
    """Base exception for registry problems."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


@dataclass(frozen=True, slots=True)
class CommandParam:
    name: str
    type: str
    required: bool
    description: str


@dataclass(frozen=True, slots=True)
class CommandSpec:
    name: str
    summary: str
    mcp_tool: str
    params: tuple[CommandParam, ...]


@dataclass(frozen=True, slots=True)
class Registry:
    version: int
    commands: dict[str, CommandSpec]

    def get(self, command: str) -> CommandSpec | None:
        return self.commands.get(command)


def _registry_path() -> Path:
    return Path(__file__).with_name("registry.yaml")


def load_registry(path: Path | None = None) -> Registry:
    target = path or _registry_path()
    try:
        content = yaml.safe_load(target.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RegistryError("registry_not_found", f"Registry file not found: {target}") from exc

    return _validate_registry(content, source=str(target))


def _validate_registry(raw: Any, source: str) -> Registry:
    if not isinstance(raw, dict):
        raise RegistryError("registry_invalid_root", "Registry root must be a mapping", {"source": source})

    version = raw.get("version")
    if not isinstance(version, int):
        raise RegistryError("registry_invalid_version", "Registry version must be an integer", {"source": source})

    commands_raw = raw.get("commands")
    if not isinstance(commands_raw, dict) or not commands_raw:
        raise RegistryError(
            "registry_invalid_commands",
            "Registry commands must be a non-empty mapping",
            {"source": source},
        )

    commands: dict[str, CommandSpec] = {}
    for name, spec in commands_raw.items():
        if not isinstance(name, str) or not name:
            raise RegistryError("registry_invalid_command_name", "Command name must be a non-empty string")
        if name in commands:
            raise RegistryError("registry_duplicate_command", f"Duplicate command: {name}")
        commands[name] = _validate_command(name, spec)

    return Registry(version=version, commands=commands)


def _validate_command(name: str, raw: Any) -> CommandSpec:
    if not isinstance(raw, dict):
        raise RegistryError("registry_invalid_command", f"Command '{name}' must map to an object")

    summary = raw.get("summary")
    mcp_tool = raw.get("mcp_tool")
    params_raw = raw.get("params", [])

    if not isinstance(summary, str) or not summary.strip():
        raise RegistryError("registry_invalid_summary", f"Command '{name}' missing valid summary")
    if not isinstance(mcp_tool, str) or not mcp_tool.strip():
        raise RegistryError("registry_invalid_mcp_tool", f"Command '{name}' missing valid mcp_tool")
    if not isinstance(params_raw, list):
        raise RegistryError("registry_invalid_params", f"Command '{name}' params must be a list")

    params = tuple(_validate_param(name, item, idx) for idx, item in enumerate(params_raw))
    _ensure_param_uniqueness(name, params)
    return CommandSpec(name=name, summary=summary.strip(), mcp_tool=mcp_tool.strip(), params=params)


def _validate_param(command: str, raw: Any, idx: int) -> CommandParam:
    if not isinstance(raw, dict):
        raise RegistryError("registry_invalid_param", f"Command '{command}' param #{idx} must be an object")

    pname = raw.get("name")
    ptype = raw.get("type")
    required = raw.get("required")
    description = raw.get("description")

    if not isinstance(pname, str) or not pname.strip():
        raise RegistryError("registry_invalid_param_name", f"Command '{command}' param #{idx} has invalid name")
    if not isinstance(ptype, str) or not ptype.strip():
        raise RegistryError("registry_invalid_param_type", f"Command '{command}' param '{pname}' has invalid type")
    if not isinstance(required, bool):
        raise RegistryError("registry_invalid_param_required", f"Command '{command}' param '{pname}' required must be bool")
    if not isinstance(description, str) or not description.strip():
        raise RegistryError(
            "registry_invalid_param_description",
            f"Command '{command}' param '{pname}' missing description",
        )

    return CommandParam(
        name=pname.strip(),
        type=ptype.strip(),
        required=required,
        description=description.strip(),
    )


def _ensure_param_uniqueness(command: str, params: tuple[CommandParam, ...]) -> None:
    seen: set[str] = set()
    for item in params:
        if item.name in seen:
            raise RegistryError(
                "registry_duplicate_param",
                f"Command '{command}' has duplicate param '{item.name}'",
            )
        seen.add(item.name)
