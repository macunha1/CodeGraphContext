"""
Project-level configuration management for CodeGraphContext.
Handles managing .cgc directory and project-specific settings like custom prompts.
"""

import json
import logging
from pathlib import Path
from typing import TypedDict, cast
from rich.console import Console

console = Console()
logger = logging.getLogger(__name__)

# Project config directory and file
PROJECT_CONFIG_DIR_NAME = ".cgc"
PROJECT_CONFIG_FILE_NAME = "config.json"


def get_project_root() -> Path:
    """Get the current working directory as project root."""
    return Path.cwd()


def get_project_config_dir(project_root: Path | None = None) -> Path:
    """Get the .cgc directory path for the project."""
    if project_root is None:
        project_root = get_project_root()
    return project_root / PROJECT_CONFIG_DIR_NAME


def get_project_config_file(project_root: Path | None = None) -> Path:
    """Get the config.json file path within .cgc directory."""
    return get_project_config_dir(project_root) / PROJECT_CONFIG_FILE_NAME


def ensure_project_config_dir(project_root: Path | None = None) -> Path:
    """Ensure .cgc directory exists and return its path."""
    config_dir = get_project_config_dir(project_root)
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir


class ProjectConfig(TypedDict):
    prompts: list[str]


def load_project_config(project_root: Path | None = None) -> ProjectConfig:
    """Validate prompt paths while preserving unrelated settings on edits."""
    config_file = get_project_config_file(project_root)
    try:
        config: object = json.loads(config_file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"prompts": []}
    except (OSError, ValueError) as exc:
        raise ValueError(f"Cannot read project settings from {config_file}") from exc

    if not isinstance(config, dict):
        raise ValueError(f"Expected an object in {config_file}")
    prompts = config.setdefault("prompts", [])
    if not isinstance(prompts, list) or not all(isinstance(path, str) and path.strip() for path in prompts):
        raise ValueError(f"Expected a list of prompt paths in {config_file}")
    return cast(ProjectConfig, config)


def save_project_config(config: ProjectConfig, project_root: Path | None = None) -> None:
    """Save project configuration to .cgc/config.json."""
    ensure_project_config_dir(project_root)
    config_file = get_project_config_file(project_root)
    config_file.write_text(json.dumps(config, indent=2), encoding="utf-8")


def _stored_prompt_path(path: Path, project_root: Path) -> str:
    if not path.is_absolute():
        return path.as_posix()
    try:
        return path.relative_to(project_root).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def add_prompt_file(prompt_path: str, project_root: Path | None = None) -> bool:
    """
    Add a custom prompt file to the project configuration.
    Validates that the file exists and prevents duplicates.
    Stores paths relative to project root.

    Returns True if successful, False otherwise.
    """
    if project_root is None:
        project_root = get_project_root()

    prompt_file = project_root / prompt_path
    if not prompt_file.exists():
        console.print(f"[red]❌ File not found: {prompt_path}[/red]")
        return False

    if not prompt_file.is_file():
        console.print(f"[red]❌ Not a file: {prompt_path}[/red]")
        return False

    prompt_path_str = _stored_prompt_path(Path(prompt_path), project_root)
    config = load_project_config(project_root)

    # Check for duplicates
    if prompt_path_str in config["prompts"]:
        console.print(f"[yellow]⚠ Prompt file already registered: {prompt_path_str}[/yellow]")
        return False

    # Add to config
    config["prompts"].append(prompt_path_str)
    save_project_config(config, project_root)

    console.print(f"[green]✅ Added prompt file: {prompt_path_str}[/green]")
    return True


def list_prompt_files(project_root: Path | None = None) -> list[str]:
    """
    Get list of registered prompt files.
    Returns list of prompt file paths.
    """
    return load_project_config(project_root)["prompts"]


def remove_prompt_file(prompt_path: str, project_root: Path | None = None) -> bool:
    """
    Remove a prompt file from the project configuration.

    Returns True if successful, False otherwise.
    """
    if project_root is None:
        project_root = get_project_root()

    prompt_path_normalized = _stored_prompt_path(Path(prompt_path), project_root)
    config = load_project_config(project_root)

    # Try to remove - check both the normalized path and original
    original_length = len(config["prompts"])
    config["prompts"] = [p for p in config["prompts"] if p not in (prompt_path, prompt_path_normalized)]

    if len(config["prompts"]) == original_length:
        console.print(f"[yellow]⚠ Prompt file not found in config: {prompt_path}[/yellow]")
        return False

    save_project_config(config, project_root)
    console.print(f"[green]✅ Removed prompt file: {prompt_path}[/green]")
    return True


def get_prompt_file_contents(project_root: Path | None = None) -> list[str]:
    """
    Load contents of all registered prompt files.
    Skips files that don't exist and logs warnings.

    Returns list of prompt file contents in order.
    """
    if project_root is None:
        project_root = get_project_root()

    contents = []
    for path in list_prompt_files(project_root):
        try:
            content = (project_root / path).read_text(encoding="utf-8").strip()
        except (OSError, ValueError) as exc:
            logger.warning("Skipping unreadable prompt file %s: %s", path, exc)
            continue
        if content:
            contents.append(content)
    return contents
