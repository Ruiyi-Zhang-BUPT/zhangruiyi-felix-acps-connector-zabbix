# Host, group and item inventory

`host.list` wraps `host.get`. Common filters are `hostids`, `groupids`,
`search` (matches visible and technical names), `status` (0 monitored,
1 unmonitored), tag filters, and a bounded `limit`.

`hostgroup.list` lists host groups. `item.list` finds items by host, group,
name/key search, exact key, item ids or value_type. When the result is large,
narrow by host and search instead of increasing the limit.

`template.list` shows a template inventory. `proxy.list` shows proxies with
status and version. For advanced fields not projected by these tools, use
`api.call` with `host.get`/`item.get`; your role still chooses whether the call
is allowed. The API catalog is pinned to Zabbix 8.0 so an unknown method is
rejected before any network request.
