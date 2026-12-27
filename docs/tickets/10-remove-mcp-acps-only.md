# 10: Remove MCP and deliver ACPs-only v0.2.0 + official Zabbix fork

**Status:** done

**Trigger:** user turn 2 — "fully ACPs-adapted Zabbix should not use MCP"; upload Zabbix and make its origin clear as a fork of official zabbix.

## Changes

- [x] Delete MCP bridge, MCP CLI command, launcher, wiki page, tests and dependency.
- [x] Re-version connector and manifest to **0.2.0**; `dependencies = []`.
- [x] Add ADR 0005; supersede ADR 0001; rewrite spec/README/glossary/wiki for ACPs-only.
- [x] Archive v0.1 MCP evidence under `docs/archive/mcp-bridge-v0.1.0/`.
- [x] Remove the DSH connector row and stop the MCP bridge; confirm DSH no longer lists `zabbix-acps` as an MCP resource.
- [x] Add guard tests: clean venv has no `mcp`; import graph loads no MCP; CLI has no `serve`.
- [x] Re-run live Zabbix acceptance at v0.2.0 (120 tests, live ok).
- [x] Create actual GitHub fork of `zabbix/zabbix`, add `acps/` adaptation and `ACPS_FORK.md` provenance.
- [x] Push updated connector repo main and verify public status / parent link / content.
