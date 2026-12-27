# ADR 0005: ACPs-only surface; remove the MCP compatibility bridge

- Status: accepted
- Date: 2026-12-27 (turn 2)
- Supersedes: ADR 0001 (dual surface)

## Context

Version 0.1.0 added an optional MCP bridge (stdio and Streamable HTTP) so the
connector could be tried in DSH's Connectors page. The user subsequently made
the direction explicit: the fully ACPs-adapted Zabbix project should **no longer
use MCP**, because MCP has protocol/dependency/deployment drawbacks and is not
the ACPs protocol family. ACPs is the intended ability-server contract.

## Decision

1. Remove the MCP bridge, its dependency, CLI command, tests, wiki page,
   launcher and DSH connector row from the active surface.
2. Keep only the ACPs-native surface: `acps-connector.json` plus
   `zabbix_acps.connector:CONNECTOR` (`capabilities()` / `invoke()`), loaded by
   the ACPs-R runtime (id allowlist patch in `patches/`).
3. Version 0.2.0. The runtime dependencies of the package become empty.
4. Archive v0.1.0 MCP evidence under `docs/archive/mcp-bridge-v0.1.0/` with a
   clear historical marker. Do not claim the DSH connector test as a current
   capability.
5. Publish the ACPs adaptation inside an actual GitHub fork of
   `zabbix/zabbix`, with `ACPS_FORK.md` and upstream commit/licence provenance.

## Consequences

- One protocol surface and no MCP dependency or listener.
- DSH's MCP Connectors page can no longer connect to this connector; that is
  intended, not a regression. DSH-side use requires an ACPs-R runtime, not MCP.
- The 32 capability definitions, 4A/RBAC, audit ledger, wiki, API catalog and
  Zabbix API client remain unchanged.
- The connector's old MCP commits remain in git history; the current tree has
  no active MCP code.
