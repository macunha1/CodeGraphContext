# MCP tools reference

## Use CodeGraphContext alongside Serena

Use Serena for definitions, references and edits. Use CodeGraphContext to
trace callers and dependencies across files. Scope queries with `repo_path`
and check the current source before relying on an indexed relationship.

The stdio server sends project guidance once in the MCP `instructions`
field. Call `get_graph_guide` for the graph schema and query examples.

Set `CGC_ENABLED_TOOLS` to a comma-separated list of tool names to expose a
smaller catalog across stdio, Streamable HTTP and legacy SSE. For example,
to expose only lookup, relationships and the guide, run

```sh
CGC_ENABLED_TOOLS=find_code,analyze_code_relationships,get_graph_guide cgc mcp start
```

An unset or empty value enables the full catalog. Unknown names fail server
initialization. The project's `mcp.json` `disabledTools` list takes precedence.
Excluded tools stay out of discovery and reject explicit calls.

## Look up tool schemas

The current catalog is generated from `src/codegraphcontext/tool_definitions.py`
during every documentation build. It includes every registered tool, required
argument, type, default, enum and nested schema for the source package version.

- [MCP workflows and result interpretation](docs/reference/mcp.md)
- [Online generated input schemas](https://codegraphcontext.github.io/reference/mcp-catalog/)
- [Runtime source registry](../src/codegraphcontext/tool_definitions.py)

For the installed server, call MCP `tools/list`. Disabled tools and older
installed packages can differ from the current source documentation. To build
locally, install `mkdocs` and `mkdocs-material`, then run `mkdocs build --clean`
from `docs/`. The pre-build hook regenerates the schema catalog automatically.
