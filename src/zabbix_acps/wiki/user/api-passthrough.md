# Using the API pass-through safely

`api.call` reaches the portion of the Zabbix 8.0 API that is not covered by a
curated tool. It accepts only methods in the pinned 232-method catalog and maps
each method to a permission:

- ordinary `*.get` methods need `monitor.read`;
- `event.acknowledge` needs `incident.respond`;
- maintenance, hosts, items, triggers, templates, graphs, dashboards, maps and
  similar monitoring-configuration objects need `monitor.write`;
- user, role, token, settings, audit, alert recipients, global macros, media
  types, scripts, actions, proxies, discovery, HTTP tests and history clearing
  need `admin.read` or `admin.write` (sensitive objects are admin-only through
  this raw pass-through; use the curated `alert.list` etc. for safe projections).

`api.methods` shows the methods allowed for your current role. Unknown methods
and the authentication-control methods `user.login`, `user.logout` and
`user.checkauthentication` are always refused, before any HTTP request.

Use the smallest possible `params` object. The connector protects secrets in
errors and audit records, but Zabbix responses can still contain personal or
operation data; handle them according to your data policy. Example:

```json
{"method": "host.get", "params": {"output": ["hostid", "host"], "limit": 5}}
```
