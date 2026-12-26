# ADR 0003: Pinned API catalog with curated, typed capabilities on top

- Status: accepted
- Date: 2026-12-27

## Context

Zabbix has 232 API methods in the 8.0 method reference. A tool for every method would flood an agent's context. Three generic tools (as in mpeirone) keep context small but make common tasks less guided and harder to policy-classify. Read-only MCP servers such as WYRE-AI show the safety value of narrow tools.

## Decision

- Ship a small set of task-oriented capabilities for everyday monitoring (hosts, items, problems, triggers, history, events, maintenance, etc.) with strict JSON schemas.
- Also ship `zabbix.acps.api.call` for full coverage of the pinned 232-method catalog. It rejects unknown methods, disallows authentication-control methods, and maps each method to a permission class.
- Ship `zabbix.acps.api.methods` so callers can discover the methods currently allowed for their role.
- Store the catalog and its provenance in `src/zabbix_acps/data/api_methods_8.0.json`; refresh through a reviewed script.

## Consequences

- Agents get ergonomic tools for the common path and an escape hatch for everything else.
- A future Zabbix version's new methods are unavailable until the catalog is refreshed, which is a deliberate allowlist property.
