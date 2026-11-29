"""Ingest Markdown decision/lesson/task records into a Relate store.

Records are Markdown files with YAML frontmatter — the format projects
already keep ADRs and postmortems in. Ingest is:

- **MERGE-based and idempotent**: re-running it over the same corpus
  produces the same graph (nodes merged on ``id``, relationships merged).
- **Single-writer**: it opens the store writable, builds, checkpoints and
  closes. Serving never opens the store writable.
- **Two-pass**: pass 1 creates every node, pass 2 wires relationships, so
  records may reference each other in any file order.

Frontmatter fields beyond the common ones (``id``, ``kind``, ``title``,
``date``, ``source``) become relationships:

- ``supersedes: [ADR-009]``        -> (this)-[:SUPERSEDES]->(target)
- ``contradicts: [L-22]``          -> (this)-[:CONTRADICTS]->(target)
- ``depends_on: [ADR-002, auth]``  -> (this)-[:DEPENDS_ON]->(target)
- ``applies_to: [auth]``           -> (this)-[:APPLIES_TO]->(Component)
- ``components: [auth]``           -> alias of ``applies_to``
- ``component: auth``              -> single-value alias of ``applies_to``
- ``learned_from: INC-7``          -> (this)-[:LEARNED_FROM]->(Incident)
- ``decided_in: INC-7``            -> (this)-[:DECIDED_IN]->(Incident)
- ``blocked_by: [ADR-014]``        -> (blocker)-[:BLOCKS]->(this Task)
- ``blocks: [T-31]``               -> (this)-[:BLOCKS]->(target Task)

Every node also gets an ``EVIDENCED_BY`` edge to a ``Source`` node built
from its ``source`` field, so every answer can show its provenance.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from .schema import KIND_TO_LABEL

SCALAR_FIELDS = ("id", "kind", "title", "topic", "status", "date", "source", "summary")


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def parse_record(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        raise ValueError(f"{path}: missing YAML frontmatter")
    _, front, body = text.split("---", 2)
    meta = yaml.safe_load(front) or {}
    meta["body"] = body.strip()
    meta["_file"] = path.name
    return meta


def load_corpus(corpus_dir: Path) -> list[dict]:
    records = [parse_record(p) for p in sorted(corpus_dir.rglob("*.md"))]
    for rec in records:
        if "id" not in rec or "kind" not in rec:
            raise ValueError(f"{rec['_file']}: record needs at least id and kind")
        if rec["kind"] not in KIND_TO_LABEL:
            raise ValueError(f"{rec['_file']}: unknown kind {rec['kind']!r}")
    return records


def _as_list(value) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _node_props(rec: dict) -> dict:
    props = {}
    for field in SCALAR_FIELDS:
        if field in rec and rec[field] is not None:
            props[field] = str(rec[field])
    props["body"] = rec.get("body", "")
    return props


def _merge_rel(db, src_id: str, rel: str, dst_id: str, stats: dict) -> None:
    db.execute(
        f"MATCH (a {{id: $a}}), (b {{id: $b}}) MERGE (a)-[:{rel}]->(b)",
        {"a": src_id, "b": dst_id},
    )
    stats["relationships"] = stats.get("relationships", 0) + 1


def ingest(db, corpus_dir: Path) -> dict:
    """Ingest a corpus directory into an open writable Database. Returns stats."""
    records = load_corpus(corpus_dir)
    stats = {"records": len(records), "nodes": 0, "relationships": 0, "sources": 0}

    # Pass 0: Source nodes (provenance anchors), one per distinct source string.
    sources = sorted({str(r["source"]) for r in records if r.get("source")})
    for source in sources:
        db.execute(
            "MERGE (s:Source {id: $id}) SET s.kind = 'source', s.title = $title",
            {"id": f"src:{_slug(source)}", "title": source},
        )
        stats["sources"] += 1

    # Pass 1: nodes.
    for rec in records:
        label = KIND_TO_LABEL[rec["kind"]]
        props = _node_props(rec)
        assignments = ", ".join(f"n.{k} = ${k}" for k in props)
        db.execute(
            f"MERGE (n:{label} {{id: $id}}) SET {assignments}",
            {"id": str(rec["id"]), **props},
        )
        stats["nodes"] += 1

    # Pass 2: relationships.
    for rec in records:
        rid = str(rec["id"])
        for target in _as_list(rec.get("supersedes")):
            _merge_rel(db, rid, "SUPERSEDES", str(target), stats)
        for target in _as_list(rec.get("contradicts")):
            _merge_rel(db, rid, "CONTRADICTS", str(target), stats)
        for target in _as_list(rec.get("depends_on")):
            _merge_rel(db, rid, "DEPENDS_ON", str(target), stats)
        applies = _as_list(rec.get("applies_to")) + _as_list(rec.get("components"))
        if rec.get("component"):
            applies.append(rec["component"])
        for target in applies:
            _merge_rel(db, rid, "APPLIES_TO", str(target), stats)
        if rec.get("learned_from"):
            _merge_rel(db, rid, "LEARNED_FROM", str(rec["learned_from"]), stats)
        if rec.get("decided_in"):
            _merge_rel(db, rid, "DECIDED_IN", str(rec["decided_in"]), stats)
        for target in _as_list(rec.get("blocks")):
            _merge_rel(db, rid, "BLOCKS", str(target), stats)
        for blocker in _as_list(rec.get("blocked_by")):
            _merge_rel(db, str(blocker), "BLOCKS", rid, stats)
        if rec.get("source"):
            _merge_rel(db, rid, "EVIDENCED_BY", f"src:{_slug(str(rec['source']))}", stats)

    return stats


def build_store(store_path: str, corpus_dir: Path) -> dict:
    """Open (or create) the store at ``store_path`` writable, ingest, checkpoint."""
    import relate

    from .schema import apply_schema

    db = relate.Database(store_path)
    try:
        notes = apply_schema(db)
        stats = ingest(db, corpus_dir)
        stats["schema_notes"] = notes
        stats["node_count"] = db.node_count()
        stats["relationship_count"] = db.relationship_count()
        db.flush()
        return stats
    finally:
        db.close()
