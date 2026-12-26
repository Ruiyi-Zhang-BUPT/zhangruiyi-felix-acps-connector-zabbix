# The pinned Zabbix 8.0 API catalog

`src/zabbix_acps/data/api_methods_8.0.json` contains 232 methods extracted from
the official Zabbix 8.0 manual "Method reference" page and pinned to an upstream
source commit. The file records its source URL, version, commit, extraction
date and count.

`zabbix_acps.rbac.permission_for_method` classifies every known method:

- administrative object prefixes (user, role, token, settings, auditlog, …)
  map to admin.read for reads and admin.write for writes;
- ordinary reads (`.get`, `.getsli`, `.export`, `dashboard.widget_fields`,
  script read helpers) map to monitor.read;
- `event.acknowledge` maps to incident.respond;
- `maintenance.create/update/delete` and other normal writes map to
  monitor.write.

Unknown methods raise ConnectorInputError before any request. Three
authentication-control methods are always blocked: `user.login`, `user.logout`
and `user.checkauthentication`. To support a new Zabbix release, refresh the
catalog via a reviewed commit and re-run the classification tests. The catalog
is an allowlist, not an auto-discovered mirror.
