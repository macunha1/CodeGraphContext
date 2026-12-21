"""Resolve the MCP catalog without starting a database or background workers."""

import json
import logging
from pathlib import Path

from .tool_definitions import TOOLS, ToolDefinition

logger = logging.getLogger(__name__)


class ToolConfigurationError(ValueError):
    """The server could not determine which tools to expose."""


def _project_exclusions(path: Path) -> set[str]:
    try:
        section: object = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return set()
    except (OSError, ValueError) as exc:
        raise ToolConfigurationError(f"Cannot read tool settings from {path}") from exc

    for key in ("mcpServers", "CodeGraphContext", "tools", "disabledTools"):
        if not isinstance(section, dict):
            raise ToolConfigurationError(f"Expected an object containing {key} in {path}")
        if key not in section:
            return set()
        section = section[key]
    if not isinstance(section, list) or not all(isinstance(name, str) for name in section):
        raise ToolConfigurationError(f"Expected a list of tool names in {path} under disabledTools")

    names = {name.strip().removeprefix("codegraphcontext_") for name in section if name.strip()}
    if "add_code_to_folder" in names:
        names.remove("add_code_to_folder")
        names.add("add_code_to_graph")
    unknown = names - TOOLS.keys()
    if unknown:
        logger.warning("Ignoring unknown disabled tools in %s: %s", path, ", ".join(sorted(unknown)))
    return names


def select_tools(project_root: Path, enabled_tools: str | None) -> dict[str, ToolDefinition]:
    """Apply project exclusions last, preserving the registry's discovery order."""
    enabled = (enabled_tools or "").strip()
    names = set(TOOLS)
    if enabled:
        names = {name.strip() for name in enabled.split(",") if name.strip()}
        if not names:
            raise ToolConfigurationError("CGC_ENABLED_TOOLS must contain at least one tool name")
        unknown = names - TOOLS.keys()
        if unknown:
            raise ToolConfigurationError(f"Unknown tools in CGC_ENABLED_TOOLS: {', '.join(sorted(unknown))}")
    names.difference_update(_project_exclusions(project_root / "mcp.json"))
    return {name: tool for name, tool in TOOLS.items() if name in names}
