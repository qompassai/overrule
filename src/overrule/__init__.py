"""Overrule — project memory for coding agents, backed by a Relate graph.

A decision stands until it is overruled. Overrule stores a project's
decisions, lessons, tasks, incidents and their provenance as a property
graph in Relate (pinned 1.4.0) and serves read-only domain tools over MCP
so a coding agent can ask *why* things are the way they are — and what a
change would invalidate — instead of re-litigating settled questions.
"""

__version__ = "0.1.0"
