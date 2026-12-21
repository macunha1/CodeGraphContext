"""Startup instructions and the on-demand reference for graph queries."""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

BASE_INSTRUCTIONS = (
    "Use CodeGraphContext for cross-file relationships and impact analysis. "
    "Scope queries to the repository. Check results against current source and language-server references. "
    "Report stale, unresolved or truncated results. Missing edges do not prove code is unused."
)
LLM_SYSTEM_PROMPT = BASE_INSTRUCTIONS + " Call get_graph_guide for the schema and query examples."

CODE_GRAPH_GUIDE = """# Graph Schema Reference

## Locate a symbol

Use tools/list to see which operations this server exposes. If available,
list_indexed_repositories gives you the repository's absolute path. Pass that
path as repo_path to find_code and analyze_code_relationships. Use graph_name
only when the active backend supports named graphs.

For example, to inspect callers of a function named parse_order, start with
find_code({"query": "parse_order", "repo_path": "/work/orders"}). Confirm
the definition and file with the language server. Then call
analyze_code_relationships with these arguments:

    {"query_type": "find_callers", "target": "parse_order",
     "repo_path": "/work/orders", "context": "/work/orders/orders/parser.py",
     "result_limit": 20}

Use find_callees to follow outgoing calls. For transitive impact, start with
find_all_callers or find_all_callees at depth 2. For call_chain, use a target
like "submit_order->parse_order". The meaning of context varies by query type.
Check result_limit, truncated and diagnostics before drawing conclusions.
A watcher can lag and an index can miss dynamic calls. Check current source,
references and tests with Serena or the project's language server before editing.

## Common nodes and edges

- Repository has name and path. CONTAINS can lead through Directory nodes to File.
- File has path, relative_path and name. Follow CONTAINS to declarations.
- Function and Class have name, path, line_number, end_line and lang. Source
  and decorators depend on the parser. A Function can also have args,
  class_context and cyclomatic_complexity.
- Class links to methods via CONTAINS and to base classes via INHERITS.
- CALLS runs from caller to callee. File-level calls can also originate in File.
- IMPORTS links a file to an imported module. Use find_importers or module_deps
  to investigate dependencies. Use overrides to check polymorphic dispatch.

## Read-only Cypher

Prefer relationship tools. If execute_cypher_query is available and you need a
custom projection, bound the result and filter on the indexed path. For example,
pass this as cypher_query with params {"file": "/work/orders/orders/parser.py"}:

    MATCH (f:Function)
    WHERE f.path = $file
    RETURN f.name, f.line_number
    ORDER BY f.line_number
    LIMIT 20

Check backend support for the chosen syntax. A row limit alone cannot bound the
work of a variable-length traversal. Use bounded relationship queries for those.
"""


def build_system_prompt(project_root: Path | None = None, *, guide_available: bool = True) -> str:
    """Prepend the active project's registered prompts to the stdio instructions."""
    instructions = LLM_SYSTEM_PROMPT if guide_available else BASE_INSTRUCTIONS
    try:
        from codegraphcontext.cli.project_config import get_prompt_file_contents

        prompts = get_prompt_file_contents(project_root)
    except (ImportError, OSError, TypeError, ValueError) as exc:
        logger.warning("Could not load project prompts, using base instructions: %s", exc)
        return instructions

    if not prompts:
        return instructions
    sections = [f"# Custom Instructions {i}\n\n{content}" for i, content in enumerate(prompts, 1)]
    return "\n\n".join([*sections, "---", instructions])
