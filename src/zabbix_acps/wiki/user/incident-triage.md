# Incident triage with Zabbix

Use this sequence to investigate an alert without making changes:

1. Call `problem.list` with `limit: 20` to see active problems. Filter by
   `severities: [4, 5]` for high and disaster severity events.
2. Call `event.list` for the affected host to inspect recent problem and
   recovery events.
3. Call `host.list` with the hostid to obtain interfaces, host groups and tags.
4. Call `item.list` for the host, then `history.get` for one or two itemids and
   a narrow time range. Zabbix has no offset paging: keep `limit` modest and
   page by time.

If the issue is understood and your role allows `incident.respond`, use
`event.acknowledge` with the eventid, the action `acknowledge` and a concise
message. The message is stored in Zabbix and can be audited. Use `close` only
when your procedure allows manual closure.

A `viewer` role can do every read in this guide but cannot acknowledge or modify
anything. An `operator` may also create a maintenance window for planned work.
Zabbix's own user role and host-group permissions remain an independent limit.
