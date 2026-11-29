# Demo script (≤ 2 minutes)

Screen-recorded walkthrough of Overrule on the synthetic **Northstar**
corpus. Every beat is also runnable from the CLI fallback (right column),
so nothing depends on an MCP host behaving on recording day. All commands
run from the repo root in the project venv.

**Setup (before recording):** store built (`--store store ingest corpus`),
terminal with the repo open, MCP-capable agent configured with
`python -m overrule.server store`.

| Time | Beat | CLI fallback |
|---|---|---|
| 0:00–0:25 | **The setup.** "An agent is asked to swap the auth library. Flat search over the project docs returns three plausible, conflicting documents: ADR-009 (cookie sessions), ADR-014 (server-side sessions), ADR-016 (a proposal to swap to AuthLib-C). Search can't say which one is *law*." Show the three records side by side. | `ls corpus/decisions/` |
| 0:25–0:55 | **The brief.** The agent calls `brief("authentication")` instead. On screen: current decision **ADR-014**, the chain it overruled (**ADR-009**), the incident that forced it (**INC-7**), and its provenance source. | `python -m overrule.cli brief authentication` |
| 0:55–1:20 | **The warning search can't give.** Same answer includes lesson **L-22** — learned from INC-7 — which *contradicts* the naive in-place swap proposed in ADR-016, and shows tasks **T-31** and **T-12** blocked by ADR-014. The agent's plan changes: migration path first, benchmarks second. | `python -m overrule.cli lessons auth` · `python -m overrule.cli blocked` |
| 1:20–1:45 | **The blast radius.** `impact_of_change("auth")`: the gateway and web-app are in reach through `DEPENDS_ON`, with their own decisions and lessons (L-30, ADR-019) — the swap is not an auth-only change. | `python -m overrule.cli impact auth` |
| 1:45–2:00 | **It's real, and it's read-only.** Show the committed persistent store (`store/`), the README's "How Overrule uses Relate" section, and one write attempt through the serving path being refused. Closing line: "A decision stands until it is overruled — and now the agent can check the rulings." | `relate serve --database store --mcp stdio --read-only` + a `write_cypher` call → `unknown tool` |

## Recording notes

- The entrant records and narrates the video personally (contest rules:
  the demo video must be the entrant's own work), uploads it publicly,
  and links it in the submission. Target: record Dec 10 morning.
- No third-party media, music, or screenshots from other products.
- Keep the full commands visible in frame for at least one beat —
  reproducibility is a judged criterion.
