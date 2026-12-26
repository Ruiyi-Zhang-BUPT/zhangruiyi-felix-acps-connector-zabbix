# Reading history and trends

`history.get` returns raw values for one or more item IDs. A Zabbix item's
`value_type` selects the correct history table. If you omit `value_type`, the
connector looks up each item with `item.get`; if multiple value types are
present it groups the item IDs and queries each group separately. The response
is merged and sorted newest first.

Supply `time_from` and `time_to` as Unix seconds or ISO 8601 strings. Keep
`limit` at or below 5000. There is no cursor/offset paging in Zabbix: page by
narrowing the time range. Historic values and log messages can be sensitive;
respect your organisation's data-handling policy and use the smallest useful
limit.

`trend.get` reads aggregated min/avg/max trend data. It is cheaper than raw
history for long time ranges. Example: call `item.list` on a host, choose a
numeric item, then call `trend.get` for the last 24 hours.
