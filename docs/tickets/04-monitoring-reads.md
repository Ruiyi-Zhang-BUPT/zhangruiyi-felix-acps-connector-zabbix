# 04: Curated monitoring read capabilities

**Status:** done

**What to build:** host/hostgroup/item/history/trend/trigger/problem/event/alert/template/maintenance/map/graph/dashboard/proxy/service/sla reads with strict schemas and Zabbix API option shaping.

**Blocked by:** 02, 03

## Acceptance criteria

- [x] each read capability validates inputs before network and calls the right Zabbix method.
- [x] filters (`hostids`, `groupids`, `search`, time ranges, limits, severities) map to proper Zabbix params; limits are bounded.
- [x] user.list and auditlog.list require admin.read; all normal reads are viewer-level.
- [x] fixture tests cover request shape, empty results, Zabbix error and unexpected type/shape.
