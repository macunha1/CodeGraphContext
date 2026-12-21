"""CodeGraphContext CLI and MCP server."""


def get_version() -> str:
    """Report the installed distribution across CLI, stdio and HTTP."""
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("codegraphcontext")
    except PackageNotFoundError:
        return "0.0.0-dev"
