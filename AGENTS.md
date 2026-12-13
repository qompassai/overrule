# AGENTS.md — overrule

## What this repo is

Overrule is project memory for coding agents. It turns a software
project's decisions, lessons, tasks, incidents and their provenance into
a Relate graph, and gives coding agents read-only MCP tools that answer
the questions a flat file store cannot: why is it done this way, what
does changing this invalidate, and which hard-won lesson applies here?

A decision stands until it is overruled — `SUPERSEDES` is a first-class
relationship: the graph remembers every ruling, the ruling that replaced
it, the incident that forced the change, and the lesson that now guards
it. Other relationships include `CONTRADICTS`, `BLOCKS`, `APPLIES_TO`,
`LEARNED_FROM`, `DECIDED_IN`, `DEPENDS_ON`, and `EVIDENCED_BY`.

## Layout

- `src/` — Python package (`overrule`), per `pyproject.toml`.
- `corpus/` — Markdown decision records ingested into the graph.
- `store/` — the committed directory store (durable, WAL + checkpoints),
  inspectable with the Relate CLI and rebuildable from `corpus/`.
- `tests/` — test suite.
- `docs/DEMO.md` — demo notes.
- `pyproject.toml`, `requirements.txt`, `flake.nix` / `flake.lock`.

## Build, run, entry points

- Python >= 3.11 (`pyproject.toml`); dependencies include
  `relate-db==1.4.0`, `mcp==2.3.0`, and `pyyaml==6.0.4`.
- Console scripts: `overrule` (`overrule.cli:main`) and
  `overrule-server` (`overrule.server:main`).
- `nix develop` — dev shell with the pinned toolchain (python312).
- `nix flake check` — evaluates the shell; the hermetic gate this stack
  supports today (per `flake.nix`).
- No runtime API key: nothing in Overrule calls an LLM or any paid
  service (per README.md).

## Conventions

- Ingest uses the embedded Python Relate client in-process (no server
  lifecycle): Markdown records are MERGEd into the persistent store —
  idempotent, single-writer.
- Read-only serving is enforced twice: the MCP server exposes only
  read-only domain tools, and it opens the store with Relate's read-only
  access mode, under which the engine itself refuses writes.
- Storage mode is the directory store committed at `store/`, chosen so
  the exact graph the demo runs on can be inspected and rebuilt.

## Pointers

- Project memory, where present, lives under `.agents/memory/`.
- Skills, where present, live in the repo's skills slots — see
  `CLAUDE.md` for the Claude Code discovery path.
- `README.md` is the full product description.
