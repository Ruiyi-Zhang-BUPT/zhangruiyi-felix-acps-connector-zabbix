# 09: Triage and fixes for the fresh-context 0.1.0 code review

**Status:** done (re-review PASS; R1–R4 follow-ups resolved)

**Triage state:** review findings confirmed and moved to `ready-for-agent` then fixed in
this ticket. Report: `docs/archive/mcp-bridge-v0.1.0/code-review.md` (baseline FAIL).

## Confirmed blockers and disposition

| ID | Severity | Finding | Disposition |
|---|---|---|---|
| B1 | High | Loopback MCP HTTP had no Host/Origin validation (DNS rebinding could reach local administrator). | Fixed: `TransportSecuritySettings(enable_dns_rebinding_protection=True)` with loopback allowed hosts/origins; regression tests 421 forged Host, 403 foreign Origin, allowed Origin 200; bearer HTTP tests added. |
| S1 | High | `host.list`/`maintenance.list` sent removed `selectGroups`. | Fixed: `selectHostGroups` (Zabbix 8.0), request-shape + response tests; live script reads `hostgroups`. |
| S2 | Medium | `map.list` sent `mapids`/`mapid`. | Fixed: `sysmapids` request filter and `sysmapid` output; tests. |
| B2 | Medium | `api.call` let viewer read alert recipient/message fields via `output: extend`. | Fixed: alert, usermacro, mediatype, proxy, httptest reads are administrator-only in `api.call`; curated `alert.list` remains viewer with minimised fields. ADR 0004. |
| B3 | Medium | Operator could write actions, webhook media, global macros, scripts, history.clear. | Fixed: explicit `monitor.write` object allowlist; all other write objects default to `admin.write`; tests pin both sides. ADR 0004. |
| S3 | Medium | `maintenance.update duration_seconds` without `active_since` did not move `active_till`. | Fixed: fetch current `active_since` via `maintenance.get` and compute new `active_till`; tests. |
| S4 | Medium | `history.get` limit applied per value type (up to 5×). | Fixed: merge, sort, slice to `limit`; mixed-type limit test. |
| B4 | Medium | Oversize test vacuous; security/param paths untested. | Fixed: 14 review regression tests plus 2 MCP security tests; oversize now asserts "exceeds"; redirect, bearer HTTP, shape tests added. |
| S5/S6 | Low | Ticket/green drift; provenance count. | Fixed: tickets marked done, green re-recorded; 232 methods include `apiinfo.version` in both source and reference snapshot; docs state that. |
| B6/B7/B8 | Low | Principals file mode not enforced; audit read race/chmod parent; validator fail-open type/pattern; value_type 6. | Fixed: mode 0600 check, shared read lock, only chmod newly-created parent, unknown type rejected, `fullmatch`, value_type 6. |
| B5/B11 | Low | Session refresh; CLI eager imports MCP; audit full-rewrite boundary. | Documented as residual boundaries; not blocking. CLI imports MCP because it is a declared dependency. |

## Acceptance

- Full suite: **122 passed** with optional ACPs-R reference tests on `PYTHONPATH`.
- Live re-run after fix: see `docs/evidence/live/` (updated with selectHostGroups, map sysmapid, auth method).
- Re-review sign-off appended to `docs/archive/mcp-bridge-v0.1.0/code-review.md`.
