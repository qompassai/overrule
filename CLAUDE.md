# CLAUDE.md — overrule

Read `AGENTS.md` first: it is the primary instruction file for this repo.
Do not assume another instruction file was auto-loaded. If anything here
conflicts with `AGENTS.md`, surface the conflict instead of silently
weakening the repo's rules.

## Claude Code notes

- Skills discovery: `.claude/skills/` is the Claude Code skills slot for
  this repo, where skills are present.
- Project memory, where present, lives under `.agents/memory/`.
- Preserve the read-only serving boundary described in `AGENTS.md`:
  the MCP tools are read-only and the store is opened read-only; ingest
  is the separate, single-writer MERGE path from `corpus/`.
- Verification: `nix flake check` is the hermetic gate named in
  `flake.nix`; the Python test suite lives in `tests/`.
