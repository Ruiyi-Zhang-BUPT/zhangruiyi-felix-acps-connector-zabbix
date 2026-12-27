# Post-re-review follow-ups (after reviewer PASS)

The fresh-context reviewer marked all original blockers closed and re-review
verdict PASS in `code-review.md`. It also reported one Medium follow-up and
several Low notes. This addendum records their resolution.

| ID | Follow-up | Resolution |
|---|---|---|
| R1 | `transport_security_for("0.0.0.0", port)` only allowed Host `0.0.0.0:port`, so a bearer-mode wildcard bind rejected legitimate Host headers such as `127.0.0.1:port`. | Fixed. In bearer mode only, a wildcard bind (`0.0.0.0`, `::`) disables Host/Origin allow-listing with a warning because no Host name can be known and the bearer token remains required on every tool call. Loopback and explicit-host binds still enforce the allow-list. New test starts a wildcard bind in bearer mode and completes a valid token MCP call to `127.0.0.1:port`. Non-loopback binds in loopback mode are still refused before binding. |
| R2 | Old vacuous oversize test remained beside the real one. | Removed the old test; `test_review_fixes.py::test_oversized_response_really_hits_the_size_limit` asserts the real size-limit path. |
| R3 | `maintenance.update duration_seconds` was measured from the original `active_since`, so an expired window could get a past `active_till`. | Documented in the schema description: duration is measured from the current window's `active_since` (fetched if omitted); pass an explicit `active_since` to rebase an expired window. |
| R4 | `action.get`, `correlation.get`, `discoveryrule.get`, `discoveryruleprototype.get`, `drule.get`, `report.get` remained `monitor.read` via raw `api.call`. | Moved those read objects to `admin.read` as well; their curated views, where present, remain unchanged. Final allowed-method counts: viewer 42, responder 43, operator 116, administrator 229 of 232. |
| R5 | Persistence wording over-claimed a maintenance row surviving a restart. | Spec/live README now cite `kalilab-persistence-probe` (hostid 10822) and the 2 GiB PVC across all-stop→all-start as the persistence evidence; maintenance ids 2/3 were created outside that cycle. |

Final suite after these follow-ups: **122 passed** (`docs/evidence/green.txt`).
The live bridge was restarted with this final code and DSH reconnected; the
DSH call after that restart is recorded in `live/dsh-connector-tool-calls.json`.

Final delivery: main is pushed at https://github.com/Ruiyi-Zhang-BUPT/zhangruiyi-felix-acps-connector-zabbix (feature commit `38b846f`, docs `aa5fdb8`; see GitHub for the latest docs commit).
