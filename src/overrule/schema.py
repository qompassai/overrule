"""The Overrule graph schema.

Node labels and their key properties (every node also carries ``id``,
``kind``, ``title``, ``date``, ``source`` and ``body`` provenance fields):

- ``Decision``  — an architecture/project decision record (ADR-style).
  Extra: ``topic``, ``status`` (``current`` | ``superseded`` | ``proposed``).
- ``Lesson``    — a hard-won lesson, usually learned from an incident.
- ``Task``      — a unit of work. Extra: ``status`` (``open`` | ``blocked`` | ``done``).
- ``Incident``  — a production incident / postmortem subject.
- ``Component`` — a part of the system decisions and lessons apply to.
- ``Source``    — the artefact a fact came from (provenance anchor).

Relationships:

- ``SUPERSEDES``    Decision -> Decision   (the overruling relation)
- ``CONTRADICTS``   any -> any             (a lesson can contradict a decision, etc.)
- ``DEPENDS_ON``    any -> Decision|Component
- ``BLOCKS``        Decision|Incident -> Task
- ``APPLIES_TO``    Decision|Lesson|Task -> Component
- ``LEARNED_FROM``  Lesson -> Incident
- ``DECIDED_IN``    Decision -> Incident   (decision made in response to an incident)
- ``EVIDENCED_BY``  any -> Source          (provenance)
"""

LABELS = ["Decision", "Lesson", "Task", "Incident", "Component", "Source"]

KIND_TO_LABEL = {
    "decision": "Decision",
    "lesson": "Lesson",
    "task": "Task",
    "incident": "Incident",
    "component": "Component",
}


def apply_schema(db) -> list[str]:
    """Create uniqueness constraints on ``id`` per label, where supported.

    Returns a list of notes (constraints created or skipped). Schema DDL is
    a convenience here — correctness of the tools does not depend on it —
    so failures are reported, not raised.
    """
    notes: list[str] = []
    for label in LABELS:
        stmt = (
            f"CREATE CONSTRAINT overrule_{label.lower()}_id IF NOT EXISTS "
            f"FOR (n:{label}) REQUIRE n.id IS UNIQUE"
        )
        try:
            db.execute(stmt)
            notes.append(f"constraint ok: {label}.id")
        except Exception as exc:  # noqa: BLE001 - recorded, not fatal
            notes.append(f"constraint skipped for {label}: {exc}")
    return notes
