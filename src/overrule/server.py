"""Overrule MCP server (stdio) — read-only domain tools over the graph.

Read-only is enforced twice, by construction:

1. This server exposes exactly five tools, all read-only domain queries.
   There is no write tool to call.
2. The store is opened with Relate's read-only access mode
   (``relate.connect(..., read_only=True)``), under which the engine
   itself refuses every write with ``WriteOnReadOnlyAccessDatabase``.

Usage: ``python -m overrule.server [STORE_PATH]`` (default ``./store``).
"""

from __future__ import annotations

import os
import sys

import relate
from mcp.server.mcpserver import MCPServer

from . import queries

STORE_PATH = os.environ.get("OVERRULE_STORE", sys.argv[1] if len(sys.argv) > 1 else "store")

mcp = MCPServer("overrule")

_conn = None


def conn():
    """The read-only connection, opened lazily on the serving thread."""
    global _conn
    if _conn is None:
        _conn = relate.connect(STORE_PATH, read_only=True)
    return _conn


@mcp.tool()
async def decision_context(topic: str) -> dict:
    """Current decision on a topic, its supersession chain, contradictions, provenance."""
    return queries.decision_context(conn(), topic)


@mcp.tool()
async def impact_of_change(component: str) -> dict:
    """Blast radius of changing a component: decisions, lessons and tasks in reach."""
    return queries.impact_of_change(conn(), component)


@mcp.tool()
async def blocked_work() -> dict:
    """Open tasks and the decisions/incidents blocking them."""
    return queries.blocked_work(conn())


@mcp.tool()
async def lessons_for(component: str) -> dict:
    """Lessons applying to a component, ranked, each with the incident it came from."""
    return queries.lessons_for(conn(), component)


@mcp.tool()
async def brief(topic: str) -> dict:
    """One-call briefing: current decision + components + lessons + blocked tasks."""
    return queries.brief(conn(), topic)


def main() -> None:
    conn()  # fail fast if the store is missing/unreadable, before serving
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
