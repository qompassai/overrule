"""Kill-gate checks for the Overrule / Relate entry (gate: Wed Dec 3, 18:00 PT).

Four checks, each with a positive control — a control that proves the
check would catch the failure it claims to catch:

1. **Round-trip** — pinned Relate 1.4.0 installs and the embedded Python
   client round-trips the schema + corpus.
   Control: queries for a nonexistent label/id return empty (reads are
   real, not fabricated); ingest is idempotent (same counts twice).
2. **Persistence** — a store built from the corpus survives a restart
   (a fresh subprocess, read-only) with data and edges intact.
   Control: a fresh empty store reports zero nodes in the same harness.
3. **MCP end-to-end** — a real MCP client (the official SDK over stdio)
   calls ``decision_context`` and gets the correct multi-hop answer
   (current decision + supersession chain).
   Control: an unknown topic returns an explicit empty result, and the
   tool list is exactly the five read-only tools.
4. **Write refusal** — a write attempted through the serving path is
   refused: (a) the MCP server has no write tool (call errors), and
   (b) the engine refuses writes on the read-only connection.
   Control: the identical CREATE succeeds on a writable connection, so
   the refusal is enforcement, not a broken statement.

Run: ``.venv/bin/python tests/test_kill_gate.py`` (exit 0 = gate holds).
Also pytest-compatible.
"""

from __future__ import annotations

import asyncio
import importlib.metadata
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

CORPUS = ROOT / "corpus"

RESULTS: list[tuple[str, bool, str]] = []


def record(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")
    return ok


def _build_store(tmp: Path) -> str:
    from overrule.ingest import build_store

    store = str(tmp / "store")
    build_store(store, CORPUS)
    return store


def _counts(store: str) -> tuple[int, int]:
    import relate

    conn = relate.connect(store, read_only=True)
    try:
        cur = conn.cursor()
        cur.execute("MATCH (n) RETURN count(*) AS n")
        nodes = cur.fetchall()[0]["n"]
        cur.execute("MATCH ()-[r]->() RETURN count(*) AS n")
        rels = cur.fetchall()[0]["n"]
        return nodes, rels
    finally:
        conn.close()


def gate1_round_trip() -> bool:
    ok = True
    version = importlib.metadata.version("relate-db")
    ok &= record("gate1: relate-db pinned at 1.4.0", version == "1.4.0", f"(found {version})")

    import relate

    from overrule.ingest import build_store

    with tempfile.TemporaryDirectory() as td:
        store = str(Path(td) / "store")
        stats = build_store(store, CORPUS)
        ok &= record(
            "gate1: corpus ingests",
            stats["records"] >= 15 and stats["node_count"] >= 19,
            f"(records={stats['records']}, nodes={stats['node_count']}, rels={stats['relationship_count']})",
        )
        # Idempotency: a second ingest changes nothing.
        stats2 = build_store(store, CORPUS)
        ok &= record(
            "gate1: ingest idempotent",
            stats2["node_count"] == stats["node_count"]
            and stats2["relationship_count"] == stats["relationship_count"],
            f"(nodes {stats['node_count']}->{stats2['node_count']}, rels {stats['relationship_count']}->{stats2['relationship_count']})",
        )
        # Round-trip the signature edge.
        conn = relate.connect(store, read_only=True)
        try:
            cur = conn.cursor()
            cur.execute(
                "MATCH (a:Decision {id: 'ADR-014'})-[:SUPERSEDES]->(b:Decision) RETURN b.id AS id"
            )
            rows = cur.fetchall()
            ok &= record(
                "gate1: SUPERSEDES round-trips (ADR-014 -> ADR-009)",
                rows == [{"id": "ADR-009"}],
                f"(got {rows})",
            )
            # Positive control: reads are real — impossible queries return empty.
            cur.execute("MATCH (x:NoSuchLabel) RETURN x.id AS id")
            empty_label = cur.fetchall()
            cur.execute("MATCH (d:Decision {id: 'ADR-999'}) RETURN d.id AS id")
            empty_id = cur.fetchall()
            ok &= record(
                "gate1: control — nonexistent label/id read back empty",
                empty_label == [] and empty_id == [],
                f"(label={empty_label}, id={empty_id})",
            )
        finally:
            conn.close()
    return ok


def _restart_probe(store: str) -> dict:
    code = (
        "import relate, json;"
        f"conn = relate.connect({store!r}, read_only=True);"
        "cur = conn.cursor();"
        "cur.execute('MATCH (n) RETURN count(*) AS n'); nodes = cur.fetchall()[0]['n'];"
        "cur.execute('MATCH ()-[r]->() RETURN count(*) AS n'); rels = cur.fetchall()[0]['n'];"
        "cur.execute(\"MATCH (a:Decision {id: 'ADR-014'})-[:SUPERSEDES]->(b) RETURN b.id AS id\");"
        "edge = cur.fetchall();"
        "print(json.dumps({'nodes': nodes, 'rels': rels, 'edge': edge}));"
        "conn.close()"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=120
    )
    if out.returncode != 0:
        raise RuntimeError(f"restart probe failed: {out.stderr.strip()}")
    return json.loads(out.stdout.strip())


def gate2_persistence() -> bool:
    ok = True
    with tempfile.TemporaryDirectory() as td:
        store = _build_store(Path(td))
        before = _counts(store)
        probe = _restart_probe(store)
        ok &= record(
            "gate2: store survives restart (fresh process, read-only)",
            (probe["nodes"], probe["rels"]) == before and probe["edge"] == [{"id": "ADR-009"}],
            f"(before={before}, after=({probe['nodes']}, {probe['rels']}), edge={probe['edge']})",
        )
        # Positive control: the same probe on an empty store reports zero.
        import relate

        empty = str(Path(td) / "empty")
        db = relate.Database(empty)
        db.close()
        probe_empty = _restart_probe(empty)
        ok &= record(
            "gate2: control — empty store probes as zero",
            probe_empty["nodes"] == 0 and probe_empty["rels"] == 0 and probe_empty["edge"] == [],
            f"(got {probe_empty})",
        )
    return ok


async def _mcp_session(store: str):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "overrule.server", store],
        env=env,
    )
    return stdio_client(params)


def _tool_payload(result) -> dict:
    if getattr(result, "structuredContent", None):
        return result.structuredContent
    for item in result.content or []:
        text = getattr(item, "text", None)
        if text:
            return json.loads(text)
    raise AssertionError(f"no payload in tool result: {result}")


def gate3_mcp_end_to_end() -> bool:
    ok = True

    async def run_checks() -> None:
        nonlocal ok
        with tempfile.TemporaryDirectory() as td:
            store = _build_store(Path(td))
            async with await _mcp_session(store) as (read, write):
                from mcp import ClientSession

                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    names = sorted(t.name for t in tools.tools)
                    ok &= record(
                        "gate3: tool list is exactly the five read-only tools",
                        names
                        == ["blocked_work", "brief", "decision_context", "impact_of_change", "lessons_for"],
                        f"(got {names})",
                    )
                    result = await session.call_tool("decision_context", {"topic": "authentication"})
                    payload = _tool_payload(result)
                    decision = payload.get("decision") or {}
                    chain_ids = [c["id"] for c in payload.get("supersedes_chain", [])]
                    ok &= record(
                        "gate3: decision_context answers multi-hop (current + chain)",
                        decision.get("id") == "ADR-014" and chain_ids == ["ADR-009"],
                        f"(decision={decision.get('id')}, chain={chain_ids})",
                    )
                    brief_result = await session.call_tool("brief", {"topic": "authentication"})
                    brief_payload = _tool_payload(brief_result)
                    lesson_ids = [l["id"] for l in brief_payload.get("lessons", [])]
                    blocked_ids = [
                        t["id"] for t in brief_payload.get("tasks_blocked_by_this_decision", [])
                    ]
                    ok &= record(
                        "gate3: brief carries L-22 and blocked T-31/T-12",
                        "L-22" in lesson_ids and set(blocked_ids) == {"T-31", "T-12"},
                        f"(lessons={lesson_ids}, blocked={blocked_ids})",
                    )
                    # Positive control: unknown topic -> explicit empty, not an error or a guess.
                    unknown = await session.call_tool(
                        "decision_context", {"topic": "zzz-no-such-topic"}
                    )
                    unknown_payload = _tool_payload(unknown)
                    ok &= record(
                        "gate3: control — unknown topic returns explicit empty",
                        unknown_payload.get("decision") is None,
                        f"(got decision={unknown_payload.get('decision')})",
                    )

    asyncio.run(asyncio.wait_for(run_checks(), timeout=180))
    return ok


def gate4_write_refusal() -> bool:
    ok = True

    async def mcp_write_attempt() -> bool:
        with tempfile.TemporaryDirectory() as td:
            store = _build_store(Path(td))
            async with await _mcp_session(store) as (read, write):
                from mcp import ClientSession

                async with ClientSession(read, write) as session:
                    await session.initialize()
                    try:
                        result = await session.call_tool(
                            "write_cypher", {"query": "CREATE (x:Hack {id: 'pwned'})"}
                        )
                        texts = [
                            getattr(item, "text", "")
                            for item in (result.content or [])
                        ]
                        return bool(getattr(result, "is_error", None)) or any(
                            "Unknown tool" in t for t in texts
                        )
                    except Exception as exc:  # protocol-level refusal: no such tool
                        return "Unknown tool" in str(exc) or "not found" in str(exc).lower()

    refused_via_mcp = asyncio.run(asyncio.wait_for(mcp_write_attempt(), timeout=180))
    ok &= record(
        "gate4: write through the MCP serving path refused (no write tool)",
        refused_via_mcp,
        "",
    )

    import relate

    with tempfile.TemporaryDirectory() as td:
        store = _build_store(Path(td))
        conn = relate.connect(store, read_only=True)
        try:
            cur = conn.cursor()
            try:
                cur.execute("CREATE (x:Hack {id: 'pwned'})")
                refused = False
                detail = "write was NOT refused"
            except Exception as exc:  # noqa: BLE001 - the refusal IS the assertion
                refused = "WriteOnReadOnly" in str(exc) or "read" in str(exc).lower()
                detail = f"({type(exc).__name__}: {str(exc)[:80]})"
            ok &= record("gate4: engine refuses write on read-only connection", refused, detail)
        finally:
            conn.close()
        # Positive control: the identical CREATE succeeds on a writable open.
        db = relate.Database(store)
        try:
            db.execute("CREATE (x:Hack {id: 'control'})")
            rows = db.execute("MATCH (x:Hack) RETURN x.id AS id").data
            ok &= record(
                "gate4: control — same CREATE succeeds when writable",
                rows == [{"id": "control"}],
                f"(got {rows})",
            )
            db.execute("MATCH (x:Hack) DELETE x")
        finally:
            db.close()
    return ok


def main() -> int:
    checks = [
        ("gate1", gate1_round_trip),
        ("gate2", gate2_persistence),
        ("gate3", gate3_mcp_end_to_end),
        ("gate4", gate4_write_refusal),
    ]
    all_ok = True
    for name, fn in checks:
        try:
            all_ok &= bool(fn())
        except Exception as exc:  # noqa: BLE001 - a crashed gate is a failed gate
            all_ok = False
            record(name, False, f"EXCEPTION: {type(exc).__name__}: {exc}")
    failed = [n for n, ok_, _ in RESULTS if not ok_]
    print()
    print(f"KILL GATE: {'HOLDS' if all_ok else 'FAILS'} "
          f"({len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed)")
    if failed:
        print("failed:", ", ".join(failed))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
