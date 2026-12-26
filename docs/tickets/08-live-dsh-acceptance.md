# 08: Live Zabbix + DSH Connectors acceptance and GitHub delivery

**Status:** pending

**What to build:** use the Kali Lab Zabbix 8.0 deployment as target; run live calls and RBAC tests; add the server through DSH Connectors; capture evidence; push to GitHub.

**Blocked by:** 07 and Kali Lab deployment

## Acceptance criteria

- [ ] real Zabbix `apiinfo.version` and `user.login`/token auth verified; read + write + persisted data.
- [ ] DSH connector list shows the connector; test connection/tools list non-empty; live `whoami` returns real Zabbix version.
- [ ] docs/evidence/live contains raw JSON/CLI output and screenshot references.
- [ ] branch merged to main, GitHub repo created and pushed under Ruiyi-Zhang-BUPT.
- [ ] final report states updated official-8.0 MCP finding, residual gaps and no-secret hygiene.
