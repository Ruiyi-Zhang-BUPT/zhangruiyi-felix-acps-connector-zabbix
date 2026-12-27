# Official Zabbix fork publication evidence

Date: 2026-12-27 (Asia/Shanghai), turn 2.

- **Fork repository:** https://github.com/Ruiyi-Zhang-BUPT/zabbix
- **Parent / source:** `zabbix/zabbix` (`fork: true`, `parent.full_name:
  zabbix/zabbix`, `source.full_name: zabbix/zabbix`)
- **Fork base commit:** `5e24c5c12442a29eeedc7e09259284b983e87a5b` (upstream master; same commit as the pinned API snapshot)
- **Fork adaptation commit:** `07c8772a72a02cae1642c7ee1b4d74efc8839bbc`
- **Default branch:** `master` (ahead 1, behind 0 vs upstream base at review time)
- **Comparison:** `GET /repos/Ruiyi-Zhang-BUPT/zabbix/compare/5e24c...master`
  → `status=ahead`, `total_commits=1`, **96 changed files**: 95 added
  (ACPS_FORK.md, acps/...) + 1 modified (`README.md`, top provenance note).
  No upstream Zabbix source/configuration files besides README were changed.
- **Fork description:** Zabbix source fork (from zabbix/zabbix) with self-developed
  ACPs-native adaptation under acps/: 4A, RBAC, audit, wiki, 232-method API; no MCP.
- **Fork homepage:** standalone connector repository.
- **Fork topics:** acps, zabbix, agentic-ai, rbac.
- **Root files added:** `ACPS_FORK.md` (origin, base commit, scope, licence,
  no-MCP statement) and a provenance note prepended to `README.md`.
- **Adaptation contents under `acps/`:** the v0.2.0 ACPs-only connector
  (32 capabilities, 4A/RBAC, 232-method catalog, audit, wiki, tests, docs,
  evidence, and acps-refactored registry patch).

Reproduce checks:

```bash
gh api repos/Ruiyi-Zhang-BUPT/zabbix --jq '{fork,parent:.parent.full_name,source:.source.full_name}'
gh api repos/Ruiyi-Zhang-BUPT/zabbix/commits/master --jq .sha
gh api repos/Ruiyi-Zhang-BUPT/zabbix/contents/acps --jq '.[].name'
```
