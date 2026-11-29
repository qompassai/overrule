"""Overrule command-line interface — the fallback path for every tool.

Every MCP tool has an identical CLI form here, running the same Cypher
through the ``relate``-backed read-only connection, so no demo beat or
judge exploration depends on an MCP host working.

    python -m overrule.cli ingest corpus --store store
    python -m overrule.cli decision-context authentication
    python -m overrule.cli impact auth
    python -m overrule.cli blocked
    python -m overrule.cli lessons auth
    python -m overrule.cli brief authentication
    python -m overrule.cli stats
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import relate

from . import queries


def _ro(store: str):
    return relate.connect(store, read_only=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="overrule", description=__doc__)
    parser.add_argument("--store", default="store", help="Relate store path (default: ./store)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ingest = sub.add_parser("ingest", help="build/rebuild the store from a Markdown corpus")
    p_ingest.add_argument("corpus", help="corpus directory of Markdown records")

    p_ctx = sub.add_parser("decision-context", help="current decision + supersession chain")
    p_ctx.add_argument("topic")

    p_imp = sub.add_parser("impact", help="blast radius of changing a component")
    p_imp.add_argument("component")

    sub.add_parser("blocked", help="open tasks and their blockers")

    p_les = sub.add_parser("lessons", help="lessons applying to a component")
    p_les.add_argument("component")

    p_brief = sub.add_parser("brief", help="one-call briefing on a topic")
    p_brief.add_argument("topic")

    sub.add_parser("stats", help="store node/relationship counts")

    args = parser.parse_args(argv)

    if args.cmd == "ingest":
        from .ingest import build_store

        stats = build_store(args.store, Path(args.corpus))
        print(json.dumps(stats, indent=2))
        return 0

    conn = _ro(args.store)
    try:
        if args.cmd == "decision-context":
            out = queries.decision_context(conn, args.topic)
        elif args.cmd == "impact":
            out = queries.impact_of_change(conn, args.component)
        elif args.cmd == "blocked":
            out = queries.blocked_work(conn)
        elif args.cmd == "lessons":
            out = queries.lessons_for(conn, args.component)
        elif args.cmd == "brief":
            out = queries.brief(conn, args.topic)
        elif args.cmd == "stats":
            counts = queries.run(conn, "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n")
            rels = queries.run(conn, "MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS n")
            out = {"nodes_by_label": counts, "relationships_by_type": rels}
        else:  # pragma: no cover
            parser.error(f"unknown command {args.cmd}")
    finally:
        conn.close()
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
