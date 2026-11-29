"""The five Overrule domain queries.

Each function takes an open (read-only) Relate connection and returns
plain JSON-able dicts. The traversals are parameterized Cypher; result
composition (chain ordering, current-decision resolution, ranking) is
done in Python so the Cypher stays inside the well-trodden dialect core.
"""

from __future__ import annotations

DECISION_FIELDS = "d.id AS id, d.title AS title, d.topic AS topic, d.status AS status, d.date AS date, d.body AS body"


def run(conn, cypher: str, params: dict | None = None) -> list[dict]:
    cur = conn.cursor()
    cur.execute(cypher, params or {})
    return [dict(row) for row in cur.fetchall()]


def _decision_by_id(conn, decision_id: str) -> dict | None:
    rows = run(conn, f"MATCH (d:Decision {{id: $id}}) RETURN {DECISION_FIELDS}", {"id": decision_id})
    return rows[0] if rows else None


def _sources_for(conn, node_id: str) -> list[str]:
    rows = run(
        conn,
        "MATCH (n {id: $id})-[:EVIDENCED_BY]->(s:Source) RETURN s.title AS source",
        {"id": node_id},
    )
    return [r["source"] for r in rows]


def decision_context(conn, topic: str) -> dict:
    """The current decision on a topic, its supersession chain, and warnings.

    Returns the decision an agent should act on, the chain of decisions it
    overruled (newest first), anything that contradicts it, and provenance.
    """
    candidates = run(
        conn,
        f"""
        MATCH (d:Decision)
        WHERE toLower(d.topic) CONTAINS toLower($topic)
           OR toLower(d.title) CONTAINS toLower($topic)
        RETURN {DECISION_FIELDS}
        ORDER BY d.date DESC
        """,
        {"topic": topic},
    )
    if not candidates:
        return {"topic": topic, "decision": None, "candidates": [], "note": "no decision matches this topic"}

    # Prefer an explicitly current decision; else the most recent.
    chosen = next((c for c in candidates if c.get("status") == "current"), candidates[0])

    # Chain this decision overruled (what it superseded, transitively).
    chain_rows = run(
        conn,
        """
        MATCH p = (d:Decision {id: $id})-[:SUPERSEDES*0..]->(old:Decision)
        WITH old, min(length(p)) AS depth
        RETURN old.id AS id, old.title AS title, old.status AS status, old.date AS date, depth
        ORDER BY depth ASC
        """,
        {"id": chosen["id"]},
    )
    chain = [r for r in chain_rows if r["id"] != chosen["id"]]

    # Decisions that overrule the chosen one (if the chosen one is stale).
    superseding = run(
        conn,
        """
        MATCH p = (newer:Decision)-[:SUPERSEDES*1..]->(d:Decision {id: $id})
        WITH newer, min(length(p)) AS depth
        RETURN newer.id AS id, newer.title AS title, newer.status AS status, newer.date AS date, depth
        ORDER BY depth ASC
        """,
        {"id": chosen["id"]},
    )
    superseded_ids = {
        r["id"]
        for r in run(conn, "MATCH (a:Decision)-[:SUPERSEDES]->(b:Decision) RETURN b.id AS id")
    }
    current = chosen
    if superseding:
        heads = [s for s in superseding if s["id"] not in superseded_ids]
        head = heads[0] if heads else superseding[-1]
        current = _decision_by_id(conn, head["id"]) or chosen

    contradicts = run(
        conn,
        """
        MATCH (d:Decision {id: $id})-[:CONTRADICTS]-(x)
        RETURN x.id AS id, x.title AS title, labels(x)[0] AS kind
        """,
        {"id": current["id"]},
    )
    decided_in = run(
        conn,
        """
        MATCH (d:Decision {id: $id})-[:DECIDED_IN]->(i:Incident)
        RETURN i.id AS id, i.title AS title
        """,
        {"id": current["id"]},
    )

    return {
        "topic": topic,
        "decision": current,
        "is_current": current["id"] == chosen["id"] or chosen.get("status") == "current",
        "supersedes_chain": chain,
        "superseded_by": superseding,
        "contradicts": contradicts,
        "decided_in": decided_in,
        "sources": _sources_for(conn, current["id"]),
        "candidates": [{"id": c["id"], "status": c.get("status")} for c in candidates],
    }


def _component_radius(conn, component_id: str, hops: int = 2) -> list[dict]:
    rows = run(
        conn,
        f"""
        MATCH p = (c:Component {{id: $cid}})-[:DEPENDS_ON*0..{hops}]-(o:Component)
        WITH o, min(length(p)) AS distance
        RETURN o.id AS id, o.title AS title, distance
        ORDER BY distance ASC
        """,
        {"cid": component_id},
    )
    return rows


def impact_of_change(conn, component: str) -> dict:
    """Blast radius of touching a component: decisions, lessons, tasks in reach."""
    comp_rows = run(
        conn,
        "MATCH (c:Component) WHERE c.id = $cid OR toLower(c.title) CONTAINS toLower($cid) "
        "RETURN c.id AS id, c.title AS title LIMIT 1",
        {"cid": component},
    )
    if not comp_rows:
        return {"component": None, "note": f"no component matches {component!r}"}
    comp = comp_rows[0]
    radius = _component_radius(conn, comp["id"])
    ids = [r["id"] for r in radius]

    applying = run(
        conn,
        """
        MATCH (x)-[:APPLIES_TO]->(c:Component)
        WHERE c.id IN $ids
        RETURN x.id AS id, x.title AS title, labels(x)[0] AS kind,
               x.status AS status, c.id AS component
        ORDER BY kind, x.id
        """,
        {"ids": ids},
    )
    decisions = [a for a in applying if a["kind"] == "Decision"]
    lessons = [a for a in applying if a["kind"] == "Lesson"]
    tasks = [a for a in applying if a["kind"] == "Task"]

    decision_ids = [d["id"] for d in decisions]
    blocked = []
    if decision_ids:
        blocked = run(
            conn,
            """
            MATCH (d:Decision)-[:BLOCKS]->(t:Task)
            WHERE d.id IN $dids AND t.status <> 'done'
            RETURN t.id AS id, t.title AS title, t.status AS status, d.id AS blocked_by
            """,
            {"dids": decision_ids},
        )

    return {
        "component": comp,
        "affected_components": radius,
        "decisions": decisions,
        "lessons": lessons,
        "tasks": tasks,
        "blocked_tasks": blocked,
    }


def blocked_work(conn) -> dict:
    """Open tasks and what blocks them, with the blocking path spelled out."""
    rows = run(
        conn,
        """
        MATCH (b)-[:BLOCKS]->(t:Task)
        WHERE t.status <> 'done'
        RETURN t.id AS task_id, t.title AS task_title, t.status AS task_status,
               b.id AS blocker_id, b.title AS blocker_title, labels(b)[0] AS blocker_kind
        ORDER BY t.id, b.id
        """,
    )
    tasks: dict[str, dict] = {}
    for r in rows:
        entry = tasks.setdefault(
            r["task_id"],
            {"id": r["task_id"], "title": r["task_title"], "status": r["task_status"], "blocked_by": []},
        )
        entry["blocked_by"].append(
            {"id": r["blocker_id"], "title": r["blocker_title"], "kind": r["blocker_kind"]}
        )
    unblocked = run(
        conn,
        """
        MATCH (t:Task)
        WHERE t.status <> 'done' AND NOT EXISTS { MATCH (b)-[:BLOCKS]->(t) }
        RETURN t.id AS id, t.title AS title, t.status AS status
        ORDER BY t.id
        """,
    )
    return {"blocked": list(tasks.values()), "unblocked_open": unblocked}


def lessons_for(conn, component: str) -> dict:
    """Lessons that apply to a component — directly, via neighbours, or by text.

    Ranked: direct application first, then lessons applying to components
    one dependency hop away, then full-text matches over lesson text.
    Each lesson carries the incident it was learned from.
    """
    comp_rows = run(
        conn,
        "MATCH (c:Component) WHERE c.id = $cid OR toLower(c.title) CONTAINS toLower($cid) "
        "RETURN c.id AS id, c.title AS title LIMIT 1",
        {"cid": component},
    )
    if not comp_rows:
        return {"component": None, "lessons": [], "note": f"no component matches {component!r}"}
    comp = comp_rows[0]

    def with_incidents(rows: list[dict], distance: int, match: str) -> list[dict]:
        out = []
        for r in rows:
            incidents = run(
                conn,
                "MATCH (l:Lesson {id: $id})-[:LEARNED_FROM]->(i:Incident) "
                "RETURN i.id AS id, i.title AS title",
                {"id": r["id"]},
            )
            out.append({**r, "distance": distance, "match": match, "learned_from": incidents})
        return out

    fields = "l.id AS id, l.title AS title, l.date AS date, l.body AS body"
    direct = run(
        conn,
        f"MATCH (l:Lesson)-[:APPLIES_TO]->(c:Component {{id: $cid}}) RETURN {fields}",
        {"cid": comp["id"]},
    )
    neighbour_ids = [
        r["id"]
        for r in run(
            conn,
            "MATCH (c:Component {id: $cid})-[:DEPENDS_ON]-(n:Component) RETURN n.id AS id",
            {"cid": comp["id"]},
        )
    ]
    via_neighbour = []
    if neighbour_ids:
        via_neighbour = run(
            conn,
            f"""
            MATCH (l:Lesson)-[:APPLIES_TO]->(c:Component)
            WHERE c.id IN $ids
            RETURN {fields}
            """,
            {"ids": neighbour_ids},
        )
    text_matches = run(
        conn,
        f"""
        MATCH (l:Lesson)
        WHERE toLower(l.body) CONTAINS toLower($needle) OR toLower(l.title) CONTAINS toLower($needle)
        RETURN {fields}
        """,
        {"needle": comp["id"]},
    )

    seen: set[str] = set()
    ranked: list[dict] = []
    for rows, distance, match in (
        (direct, 0, "applies_to"),
        (via_neighbour, 1, "applies_to_neighbour"),
        (text_matches, 2, "text"),
    ):
        for entry in with_incidents(rows, distance, match):
            if entry["id"] not in seen:
                seen.add(entry["id"])
                ranked.append(entry)
    return {"component": comp, "lessons": ranked}


def brief(conn, topic: str) -> dict:
    """One-call agent briefing on a topic: decision + blast radius + lessons + blocks."""
    ctx = decision_context(conn, topic)
    result: dict = {"topic": topic, "decision_context": ctx}
    decision = ctx.get("decision")
    if not decision:
        return result

    components = run(
        conn,
        "MATCH (d:Decision {id: $id})-[:APPLIES_TO]->(c:Component) RETURN c.id AS id, c.title AS title",
        {"id": decision["id"]},
    )
    result["components"] = components

    lessons: list[dict] = []
    seen: set[str] = set()
    impacts: list[dict] = []
    for comp in components:
        impacts.append(impact_of_change(conn, comp["id"]))
        for lesson in lessons_for(conn, comp["id"])["lessons"]:
            if lesson["id"] not in seen:
                seen.add(lesson["id"])
                lessons.append(lesson)
    result["lessons"] = lessons
    result["impact"] = impacts

    blocks = run(
        conn,
        """
        MATCH (d:Decision {id: $id})-[:BLOCKS]->(t:Task)
        WHERE t.status <> 'done'
        RETURN t.id AS id, t.title AS title, t.status AS status
        """,
        {"id": decision["id"]},
    )
    result["tasks_blocked_by_this_decision"] = blocks
    return result
