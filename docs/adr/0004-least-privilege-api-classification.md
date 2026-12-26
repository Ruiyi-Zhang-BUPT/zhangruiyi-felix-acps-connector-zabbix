# ADR 0004: Least-privilege API classification after the 0.1.0 review

- Status: accepted
- Date: 2026-12-27

## Context

The first implementation treated every read not in the administrative object
list as `monitor.read` and every write not in that list as `monitor.write`.
The fresh-context review showed that this silently made alert recipients and
messages (via `alert.get output: extend`), global macros, media types, proxy
TLS fields and HTTP-test config readable in the pass-through even though the
curated tools hid those fields. It also gave operators remote-code/exfiltration
paths such as actions with remote commands, webhook media types and global
macros. The Zabbix role remains the final gate, but the connector should not
quietly widen the documented viewer/operator boundary.

## Decision

- `monitor.write` is an explicit allowlist of monitoring configuration objects:
  host, hostgroup, hostinterface, hostprototype, item, itemprototype, trigger,
  triggerprototype, graph, graphprototype, maintenance, map, dashboard,
  templatedashboard, template, templategroup, service, sla, iconmap, image,
  regexp, valuemap.
- Every other normal write (actions, notification media, reports, correlations,
  scripts, global/user macros, proxies, discovery, HTTP tests, history clearing,
  housekeeping, ...) is `admin.write`.
- The sensitive read objects alert, usermacro, mediatype, proxy and httptest are
  `admin.read` in `api.call`. Their curated tools (for example `alert.list`)
  remain `monitor.read` and deliberately return a minimised projection.
- An unknown/new API object defaults to administrator for write classification
  instead of falling through to operator.
- `api.call` remains a raw pass-through for administrators. It does not promise
  field masking; `alert.list` is the safe-projection path for viewers.

## Consequences

- Test `test_high_impact_operator_writes_are_administrator_only` and
  `test_sensitive_reads_require_admin_but_curated_alert_list_still_works` pin
  the boundary.
- An operator can still manage normal monitoring configuration and maintenance
  windows, but cannot change notification/remote-command/global-macro surfaces.
- Adding a new object to the operator allowlist needs a deliberate change and
  review.
