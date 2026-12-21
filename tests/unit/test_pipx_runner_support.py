"""Both setup flows must launch the installed fork, including from a pipx environment."""

import json
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from codegraphcontext.cli import config_manager, setup_wizard


@pytest.mark.parametrize("setup", ["embedded", "neo4j"])
@pytest.mark.parametrize(
    "cgc,pipx,frozen,expected_command,expected_args",
    [
        ("/bin/cgc", "/bin/pipx", False, "/bin/cgc", ["mcp", "start"]),
        ("/bin/cgc", None, False, "/bin/cgc", ["mcp", "start"]),
        (None, "/bin/pipx", False, sys.executable, ["-m", "codegraphcontext", "mcp", "start"]),
        (None, None, False, sys.executable, ["-m", "codegraphcontext", "mcp", "start"]),
        (None, None, True, sys.executable, ["mcp", "start"]),
    ],
)
def test_mcp_setup_uses_local_installation(
    tmp_path, monkeypatch, setup, cgc, pipx, frozen, expected_command, expected_args
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(setup_wizard.shutil, "which", {"cgc": cgc, "pipx": pipx}.get)
    monkeypatch.setattr(setup_wizard.sys, "frozen", frozen, raising=False)
    monkeypatch.setattr(config_manager, "load_config", lambda: {})
    monkeypatch.setattr(setup_wizard, "_save_neo4j_credentials", Mock())
    configure_ide = Mock()
    monkeypatch.setattr(setup_wizard, "_configure_ide", configure_ide)

    if setup == "embedded":
        setup_wizard.configure_mcp_client()
    else:
        setup_wizard._generate_mcp_json({})

    config = json.loads((tmp_path / "mcp.json").read_text(encoding="utf-8"))
    configure_ide.assert_called_once_with(config)
    server = config["mcpServers"]["CodeGraphContext"]
    assert server["command"] == expected_command
    assert server["args"] == expected_args
    assert isinstance(server["env"], dict)
    assert server["tools"]["disabledTools"] == []


class TestReadmeDocumentation:
    # Resolve repository root robustly across local runs and CI workspace layouts.
    # In GitHub Actions, checkout paths may be nested (e.g. /work/repo/repo).
    README_PATH = next(
        (
            candidate
            for parent in Path(__file__).resolve().parents
            for candidate in [parent / "README.md"]
            if candidate.exists()
        ),
        Path(__file__).resolve().parent.parent.parent.parent / "README.md",
    )

    def test_readme_exists(self):
        assert self.README_PATH.exists(), f"README.md not found at {self.README_PATH}"

    def test_readme_contains_pipx_command(self):
        if not self.README_PATH.exists():
            pytest.skip("README.md not found")
        content = self.README_PATH.read_text(encoding="utf-8")
        assert "pipx" in content, "README.md must mention 'pipx'"

    def test_readme_contains_pipx_run_codegraphcontext(self):
        if not self.README_PATH.exists():
            pytest.skip("README.md not found")
        content = self.README_PATH.read_text(encoding="utf-8").lower()
        assert "pipx" in content and "codegraphcontext" in content, (
            "README.md must contain both 'pipx' and 'codegraphcontext'"
        )

    def test_readme_pipx_config_has_mcp_start(self):
        if not self.README_PATH.exists():
            pytest.skip("README.md not found")
        content = self.README_PATH.read_text(encoding="utf-8")
        pipx_idx = content.lower().find("pipx")
        if pipx_idx == -1:
            pytest.skip("pipx section not yet added to README")
        nearby = content[pipx_idx : pipx_idx + 500]
        assert "mcp" in nearby.lower() and "start" in nearby.lower(), (
            "pipx section in README must include 'mcp start' args"
        )
