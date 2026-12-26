# Maintenance windows

The connector can create, update and delete Zabbix maintenance windows through
typed capabilities. These calls need the `monitor.write` permission (operator or
administrator).

A simple one-hour window for a host group:

```json
{
  "name": "Patch window",
  "description": "Kernel update",
  "groupids": ["2"],
  "duration_seconds": 3600
}
```

`maintenance.create` fills `active_since` with the current time, sets
`active_till` and adds one `timeperiods` entry when `duration_seconds` is used.
You may instead pass explicit `active_since`, `active_till` and `timeperiods`.

To update a maintenance window, call `maintenance.update` with `maintenanceid`
and at least one changed field. To remove one early, call
`maintenance.delete` with `maintenanceids`. Every call is authorised and
recorded in the connector audit chain. Use `maintenance.list` first to avoid
creating duplicate maintenance windows.
