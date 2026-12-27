# Changelog

## 0.2.0 — 2026-12-27 (turn 2)

- **Removed MCP entirely**: deleted `mcp_server.py`, MCP CLI command, launcher,
  tests, wiki page, MCP runtime dependency and the DSH connector row.
- **ACPs-native only**: active surface is `acps-connector.json` +
  `zabbix_acps.connector:CONNECTOR`; ACPs-R runtime integration remains via
  `ACPS_CONNECTOR_SPECS` and the allowlist patch.
- Added **official upstream fork provenance**: GitHub fork
  `Ruiyi-Zhang-BUPT/zabbix` from `zabbix/zabbix`, with ACPs adaptation under
  `acps/` and `ACPS_FORK.md`; repository origin documented in README.
- Archived v0.1.0 MCP bridge evidence under `docs/archive/mcp-bridge-v0.1.0/`.
- ADR 0005 supersedes ADR 0001; spec/tickets/tests updated; 116 tests pass.
- Reviewed core capabilities unchanged: 32 capabilities, 232-method Zabbix 8.0
  catalog, 4A/RBAC/audit/wiki, Zabbix 8 field mappings and security fixes.

## 0.1.0 — 2026-12-27

- Initial ACPs-R connector (`zabbix.acps`) with 32 capabilities and a generated manifest.
- 4A: principal account registry, authentication, RBAC, hash-chained audit.
- 232-method Zabbix 8.0 API catalog and permission-classified pass-through.
- 19 curated monitoring reads and 4 typed actions.
- User and tech wiki; optional MCP compatibility bridge (removed in 0.2.0).
- TDD fixture suite, live Zabbix 8.0.1 acceptance, review fixes.
