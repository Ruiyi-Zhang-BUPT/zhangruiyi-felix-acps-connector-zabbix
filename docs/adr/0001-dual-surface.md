# ADR 0001: One governed core, two surfaces (ACPs native first, MCP bridge for DSH)

> **SUPERSEDED**: v0.2.0 removed the MCP bridge. See ADR 0005.


- Status: superseded by ADR 0005 (MCP removed in v0.2.0)
- Date: 2026-12-27

## Context

The Zabbix connector must be an ACPs-native capability provider and also be verifiable from DSH's Connectors page, which manages MCP servers. The earlier ACPs-R pilot forbids MCP inside its own runtime, while the user explicitly asks for both an ACPs connector and a successful DSH connector test in this new project.

## Decision

Implement one governed core (`ZabbixService`) and expose it through two thin adapters:

1. `zabbix_acps.connector.CONNECTOR` with `capabilities()` and `invoke(capability_id, payload)`, aligned with the ACPs-R v0.2 connector contract.
2. `zabbix_acps.mcp_server` exposes the same capabilities as MCP tools over stdio and Streamable HTTP for DSH.

Authorization, input validation, audit, API access and wiki search live only in the core. The MCP bridge is a transport adapter and cannot bypass RBAC or auditing.

The ACPs-R v0.2 loader in the earlier programme hard-codes 15 connector ids. This repository does not silently reuse one of them. It supplies a minimal registry patch in `patches/` for a runtime that wants to load `zabbix.acps`; the manifest and entrypoint pass the same schema-level checks once the id is registered.

## Consequences

- The native ACPs contract stays primary; DSH connectivity is a supported, tested compatibility surface.
- Policy and audit are not duplicated, so both surfaces produce the same decision and ledger.
- Upstream ACPs-R needs an explicit registry extension before it can import this sixteenth connector.