> **Archived v0.1.0** — MCP compatibility bridge removed in v0.2.0. Content is historical.

# 08: Live Zabbix + DSH Connectors acceptance and GitHub delivery

**Status:** superseded (v0.2.0 removed the MCP bridge)

**What to build:** use the Kali Lab Zabbix 8.0 deployment as target; run live calls and RBAC tests; add the server through DSH Connectors; capture evidence; push to GitHub.

**Blocked by:** 07 and Kali Lab deployment

## Acceptance criteria

- [x] real Zabbix `apiinfo.version` and `user.login`/token auth verified; read + write + persisted data.
- [x] DSH connector list shows the connector; test connection/tools list non-empty; live `whoami` returns real Zabbix version.
- [x] docs/evidence/live contains raw JSON/CLI output and screenshot references.
- [x] main branch pushed to public GitHub repo https://github.com/Ruiyi-Zhang-BUPT/zhangruiyi-felix-acps-connector-zabbix (commit 38b846f).
- [x] final report states updated official-8.0 MCP finding, residual gaps and no-secret hygiene.
