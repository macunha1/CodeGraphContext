# Python code intelligence

Serena resolves definitions and references in the current source. CodeGraphContext
indexes the repository for caller, dependency and impact queries. Check the index
scope and freshness before drawing conclusions from a missing edge.

## Connect a client

Use Nix with flakes enabled. Start in the root of this checkout. Review the
[devenv cache settings](https://devenv.sh/guides/using-with-flakes/) in
`flake.nix` when Nix asks about the substituter and its public signing key.

Register each server once. For a client with existing managed servers, use these
entries only when testing the local checkout in place of the installed commands.
Set the working directory to the checkout root.

```json
{
  "mcpServers": {
    "serena": {
      "command": "nix",
      "args": ["develop", "--impure", "--no-update-lock-file", "--command", "serena-mcp"]
    },
    "CodeGraphContext": {
      "command": "nix",
      "args": ["develop", "--impure", "--no-update-lock-file", "--command", "cgc-mcp"],
      "env": {
        "CGC_ENABLED_TOOLS": "get_graph_guide,find_code,analyze_code_relationships,execute_cypher_query,list_indexed_repositories,get_repository_stats,add_code_to_graph,watch_directory,list_watched_paths,check_job_status,list_jobs,discover_codegraph_contexts,switch_context"
      }
    }
  }
}
```

Run the verification command below before connecting for the first time. Fetching
the Nix closure and Python dependencies can exceed a client's startup timeout.
Preparation logs go to stderr. A failed prerequisite stops the server.

For a first query, ask Serena to follow the call to `select_tools` in
`src/codegraphcontext/server.py` and find references in the CLI. List the
repositories in CodeGraphContext, index this checkout if necessary, and wait for
`check_job_status` to report completion. Query callers of `select_tools` with
`repo_path` set to the absolute checkout path. See the [tool guide](MCP_TOOLS.md)
for profile selection and graph queries.

## Verify the integration

Local development and the Code intelligence workflow share this command.

```sh
nix develop --impure --no-update-lock-file --command devenv-flake-tasks run intelligence:ci
```

The flake supplies the native task runner. From an interactive shell entered
with `nix develop --impure --no-update-lock-file`, run individual stages with
`devenv tasks run serena:check` or `devenv tasks run cgc:check`. The same graph
runs during `devenv test`.

| Stage | Responsibility |
| --- | --- |
| `cgc:prepare` | Install the editable checkout and locked runtime dependencies under `.devenv/state/venv` with uv. |
| `serena:prepare` | Prepare the Python environment and write the launcher's private configuration under `.devenv/state/serena`. |
| `serena:check` | Use the Serena REPL over stdio to resolve a definition and cross-file Python calls. |
| `cgc:check` | Index copies of the same sources with an isolated home and database, then verify both callers over stdio. |
| `intelligence:lint` | Check Nix formatting and the Python integration check. |
| `intelligence:ci` | Require all checks and verify the installed dependency set. |

The workflow exercises the development tools. The application test matrix and
release workflows keep their existing responsibilities. CI retains a Nix profile
for cache collection. Every run executes the checks, including on a cache hit.

## Maintain the environment

`.serena/project.yml` selects the portable `python` adapter. The repository
launcher passes the Nix store path of Pyright to Serena through
`ls_specific_settings.python.ls_path`. Pyright inspects the checkout's Python
environment. Serena runs in its own Nix-built interpreter. A workstation launcher
can supply another Python backend such as Zuban. Machine paths, local overrides,
memories and caches stay out of Git. The tasks leave `.venv` and
`.serena/project.local.yml` alone.

`flake.lock` pins Nixpkgs, devenv and Serena including Serena's packaging inputs.
`uv.lock` pins the application's Python resolution. To upgrade a toolchain input,
review its URL or revision in `flake.nix` and run `nix flake update <input>`.
For application dependency changes, run `uv lock` inside the shell. Review the
lock diffs, run the complete graph and reconnect the clients. Restore the
previous input and lock changes together to roll back. Restarting the launchers
recreates their configuration and synchronizes dependencies.

The flake declares x86-64 Linux, ARM64 Linux and Apple Silicon macOS. The
GitHub workflow runs on x86-64 Linux. Native wheel availability and host
libraries still matter. Fetching missing inputs requires network access.
