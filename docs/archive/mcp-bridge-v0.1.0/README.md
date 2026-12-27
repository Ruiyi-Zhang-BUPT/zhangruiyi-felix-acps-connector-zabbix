# Archived v0.1.0 MCP compatibility bridge

This folder preserves the v0.1.0 compatibility experiment: an optional MCP
bridge (stdio + Streamable HTTP) and the DSH Connectors acceptance evidence for
it. Those files are **historical only**.

The v0.1.0 bridge was removed in v0.2.0 because the user direction is ACPs-native
only (no MCP), and because MCP adds an extra compatibility surface and protocol
dependency unrelated to the ACPs contract. The active connector has no MCP
code, dependency, command, network listener, tests or DSH connector row.

Files kept for provenance:
- `code-review.md`, `review-fixes-addendum.md` — v0.1.0 two-axis review record.
- `07-mcp-bridge.md`, `08-live-dsh-acceptance.md` — superseded tickets.
- `dsh-connector-*`, `dsh-connectors-*.jpg`, `mcp-http-live.txt`, `mcp-server.log` — DSH/MCP acceptance evidence.

The ACPs-native live Zabbix evidence remains in `docs/evidence/live/`.
