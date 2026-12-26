# Getting started with the Zabbix ACPs connector

This connector gives an agent governed access to a Zabbix server. Start with
`zabbix.acps.whoami` to see the authenticated principal, role and permissions,
then call `zabbix.acps.server.status` to verify connectivity and read the
Zabbix version.

Common first calls:

- `host.list` with a short `search` or `groupids` filter to find monitored hosts.
- `problem.list` to see current problems, optionally filtered by severities.
- `wiki.search` and `wiki.read` to look up safe task recipes.
- `api.methods` to discover which Zabbix API methods your role may call.

Roles are enforced by RBAC. A viewer can read monitoring data. A responder can
also acknowledge events. An operator can manage maintenance windows and
monitoring configuration. An administrator additionally reads users, the
Zabbix audit log and the connector audit chain.

The connector never returns its Zabbix token or password. If a call is denied,
the response names the role/permission boundary and the reply is recorded in
the local audit chain.
