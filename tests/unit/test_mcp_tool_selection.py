"""Server-side tool selection applies to discovery and explicit calls."""

import asyncio
import json
import os
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from codegraphcontext.server import MCPServer
from codegraphcontext.tool_definitions import TOOLS
from codegraphcontext.tool_selection import ToolConfigurationError, select_tools


def make_server(tmp_path):
    with (
        patch("codegraphcontext.server.get_database_manager"),
        patch("codegraphcontext.server.JobManager"),
        patch("codegraphcontext.server.GraphBuilder"),
        patch("codegraphcontext.server.CodeFinder"),
        patch("codegraphcontext.server.CodeWatcher"),
    ):
        return MCPServer(cwd=tmp_path)


def test_allow_list_filters_discovery_and_calls(monkeypatch, tmp_path):
    monkeypatch.setenv("CGC_ENABLED_TOOLS", "find_code, get_graph_guide")
    with patch("codegraphcontext.server.discover_child_contexts") as discover:
        server = make_server(tmp_path)
        discover.assert_not_called()
    assert set(server.tools) == {"find_code", "get_graph_guide"}
    result = asyncio.run(server.handle_tool_call("delete_repository", {"repo_path": "."}))
    assert "disabled" in result["error"]


@pytest.mark.parametrize("enabled", ["discover_codegraph_contexts", "switch_context"])
def test_workspace_hint_waits_for_a_graph_call_and_only_suggests_enabled_tools(tmp_path, monkeypatch, enabled):
    monkeypatch.setenv("CGC_ENABLED_TOOLS", f"get_graph_guide,find_code,{enabled}")
    (tmp_path / "orders" / ".codegraphcontext").mkdir(parents=True)
    server = make_server(tmp_path)
    guide = asyncio.run(server.handle_tool_call("get_graph_guide", {}))
    assert set(guide) == {"guide"}
    with patch.object(server, "find_code_tool", side_effect=lambda **kwargs: {"results": []}):
        first = asyncio.run(server.handle_tool_call("find_code", {"query": "example"}))
        second = asyncio.run(server.handle_tool_call("find_code", {"query": "example"}))
    hint = first["_context_discovery_note"]
    assert "orders" in hint
    for name in ("discover_codegraph_contexts", "switch_context"):
        assert (name in hint) == (name == enabled)
    assert "_context_discovery_note" not in second


@pytest.mark.parametrize("selection", ["find_cdoe", ", ,"])
def test_invalid_selection_fails_loudly(monkeypatch, tmp_path, selection):
    monkeypatch.setenv("CGC_ENABLED_TOOLS", selection)
    with patch("codegraphcontext.server.get_database_manager") as database:
        with pytest.raises(ToolConfigurationError, match="CGC_ENABLED_TOOLS"):
            MCPServer(cwd=tmp_path)
        database.assert_not_called()


def test_project_deny_list_takes_precedence(monkeypatch, tmp_path):
    monkeypatch.setenv("CGC_ENABLED_TOOLS", "find_code,get_graph_guide")
    (tmp_path / "mcp.json").write_text('{"mcpServers":{"CodeGraphContext":{"tools":{"disabledTools":["find_code"]}}}}')
    server = make_server(tmp_path)
    assert set(server.tools) == {"get_graph_guide"}
    result = asyncio.run(server.handle_tool_call("find_code", {"query": "example"}))
    assert "disabled" in result["error"]


@pytest.mark.parametrize("enabled", [None, "", " "])
def test_unrestricted_catalog_is_an_independent_copy(tmp_path, enabled):
    tools = select_tools(tmp_path, enabled)
    assert list(tools) == list(TOOLS)
    tools.clear()
    assert "get_graph_guide" in TOOLS


@pytest.mark.parametrize("contents", ["{", "null", '{"mcpServers":[]}', '{"mcpServers":{"CodeGraphContext":false}}'])
def test_malformed_config_cannot_expand_access(tmp_path, contents):
    (tmp_path / "mcp.json").write_text(contents, encoding="utf-8")
    with pytest.raises(ToolConfigurationError, match="mcp.json"):
        select_tools(tmp_path, "find_code")


@pytest.mark.parametrize("disabled", [None, "find_code", ["find_code", 42]])
def test_disabled_tools_must_be_a_list_of_names(tmp_path, disabled):
    config = {"mcpServers": {"CodeGraphContext": {"tools": {"disabledTools": disabled}}}}
    (tmp_path / "mcp.json").write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(ToolConfigurationError, match="disabledTools"):
        select_tools(tmp_path, "find_code")


def test_list_cli_uses_the_project_catalog_without_connecting(tmp_path, monkeypatch):
    from codegraphcontext.cli.main import app

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CGC_ENABLED_TOOLS", raising=False)
    settings = {
        "env": {"CGC_ENABLED_TOOLS": "find_code,get_graph_guide"},
        "tools": {"disabledTools": ["codegraphcontext_find_code"]},
    }
    (tmp_path / "mcp.json").write_text(json.dumps({"mcpServers": {"CodeGraphContext": settings}}), encoding="utf-8")
    with (
        patch.dict(os.environ),
        patch("codegraphcontext.core.get_database_manager") as probe,
        patch("codegraphcontext.server.get_database_manager") as database,
    ):
        result = CliRunner().invoke(app, ["mcp", "tools"])
        assert result.exit_code == 0, result.output
        assert "get_graph_guide" in result.output
        assert "find_code" not in result.output
        assert "delete_repository" not in result.output
        probe.assert_not_called()
        database.assert_not_called()


def test_guide_rejects_unsupported_arguments(tmp_path, monkeypatch):
    monkeypatch.setenv("CGC_ENABLED_TOOLS", "get_graph_guide")
    server = make_server(tmp_path)
    result = asyncio.run(server.handle_tool_call("get_graph_guide", {"unexpected": True}))
    assert result["error_type"] == "invalid_arguments"


@pytest.mark.parametrize("contents", ["[", "[]", '{"prompts":"file"}', '{"prompts":[null]}'])
def test_bad_prompt_config_keeps_stdio_clean_and_prevents_overwrites(tmp_path, capsys, contents):
    from codegraphcontext.cli.project_config import add_prompt_file
    from codegraphcontext.prompts import LLM_SYSTEM_PROMPT, build_system_prompt

    config = tmp_path / ".cgc" / "config.json"
    config.parent.mkdir()
    config.write_text(contents, encoding="utf-8")
    assert build_system_prompt(tmp_path) == LLM_SYSTEM_PROMPT
    assert not capsys.readouterr().out
    prompt = tmp_path / "project.md"
    prompt.write_text("Custom guidance", encoding="utf-8")
    with pytest.raises(ValueError, match="config.json"):
        add_prompt_file(str(prompt), tmp_path)
    assert config.read_text(encoding="utf-8") == contents


def test_prompt_edits_preserve_unrelated_project_settings(tmp_path):
    from codegraphcontext.cli.project_config import add_prompt_file, remove_prompt_file

    config = tmp_path / ".cgc" / "config.json"
    config.parent.mkdir()
    config.write_text('{"custom": 42}', encoding="utf-8")
    prompt = tmp_path / "project.md"
    prompt.write_text("Custom guidance", encoding="utf-8")
    assert add_prompt_file("project.md", tmp_path)
    assert json.loads(config.read_text(encoding="utf-8")) == {"custom": 42, "prompts": ["project.md"]}
    assert remove_prompt_file(str(prompt), tmp_path)
    assert json.loads(config.read_text(encoding="utf-8")) == {"custom": 42, "prompts": []}
