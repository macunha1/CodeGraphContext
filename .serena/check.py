"""Compare Python references with indexed callers using the two MCP servers."""

import argparse
import asyncio
import json
import os
import re
import shutil
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

SOURCE = Path("src/codegraphcontext")
DEFINITION = SOURCE / "tool_selection.py"
CALLERS = {SOURCE / "server.py": "__init__", SOURCE / "cli/main.py": "mcp_tools"}


@asynccontextmanager
async def connect(command: str, cwd: Path, **env: str):
    for key in ("DEVENV_STATE", "UV_PROJECT_ENVIRONMENT"):
        env[key] = os.environ[key]
    params = StdioServerParameters(command=command, cwd=cwd, env=env)
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()
        yield session


async def call(client: ClientSession, name: str, **arguments: str) -> str:
    result = await client.call_tool(name, arguments)
    if result.is_error:
        raise RuntimeError(f"{name} failed with {result.content}")
    return result.content[0].text


async def check_serena(command: str) -> None:
    async with connect(command, Path.cwd(), UV_OFFLINE="1", NPM_CONFIG_OFFLINE="true") as client:
        instructions = await call(client, "initial_instructions")
        match = re.search(r"session id is `([^`]+)`", instructions)
        if not match:
            raise RuntimeError("Serena did not issue a REPL session")
        session = match[1]
        definition = await call(
            client,
            "serena_repl",
            session=session,
            code=r's.lsp.find_declaration("src/codegraphcontext/server.py", r"self.tools = (select_tools)\(")',
        )
        if json.loads(definition)["relative_path"] != str(DEFINITION):
            raise RuntimeError(f"Could not resolve select_tools from MCPServer: {definition}")
        references = await call(
            client,
            "serena_repl",
            session=session,
            code=f's.lsp.find_referencing_symbols("select_tools", "{DEFINITION}")',
        )
        by_file = json.loads(references)
        for path in CALLERS:
            # Pyright reports the assignment target as the enclosing symbol.
            # Check for calls because imports also appear in the reference list.
            groups = by_file.get(str(path), {})
            if not any("select_tools(" in ref["content_around_reference"] for refs in groups.values() for ref in refs):
                raise RuntimeError(f"Missing call in {path}: {groups}")


async def check_graph(command: str, root: Path) -> None:
    # Only index a disposable copy. The check must never modify a developer's graph.
    tree = root / "checkout"
    for path in [DEFINITION, *CALLERS]:
        (tree / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, tree / path)
    async with connect(
        command,
        tree,
        HOME=str(root / "home"),
        CGC_ALLOWED_ROOTS=str(tree),
        DEFAULT_DATABASE="falkordb",
        CGC_EMBEDDED_BUFFER_POOL_MB="256",
        CGC_ENABLED_TOOLS="add_code_to_graph,check_job_status,analyze_code_relationships",
    ) as client:
        job = json.loads(await call(client, "add_code_to_graph", repo_path=str(tree)))
        while True:
            status = json.loads(await call(client, "check_job_status", job_id=job["job_id"]))["job"]
            if status["status"] == "completed":
                break
            if status["status"] not in ("pending", "running"):
                raise RuntimeError(f"Indexing failed: {status}")
            await asyncio.sleep(0.25)

        response = await call(
            client,
            "analyze_code_relationships",
            repo_path=str(tree),
            target="select_tools",
            context=str(tree / DEFINITION),
            query_type="find_callers",
        )
        rows = json.loads(response)["results"]["results"]
        callers = {(Path(row["caller_file_path"]), row["caller_function"]) for row in rows}
        for path, name in CALLERS.items():
            if (tree / path, name) not in callers:
                raise RuntimeError(f"Missing graph caller {path}::{name}: {response}")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("server", choices=["serena", "cgc"])
    parser.add_argument("command")
    args = parser.parse_args()
    async with asyncio.timeout(120):
        if args.server == "serena":
            await check_serena(args.command)
        else:
            with TemporaryDirectory(prefix="cgc-intelligence-") as directory:
                await check_graph(args.command, Path(directory).resolve())


if __name__ == "__main__":
    asyncio.run(main())
