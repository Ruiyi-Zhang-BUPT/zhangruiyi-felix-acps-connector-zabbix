# Live acceptance — Zabbix 8.0.1 + DSH Connectors

Date: 2026-12-27 (Asia/Shanghai). These are separate from fixture/unit tests.

## Target

- Real Zabbix 8.0.1 deployed on the Kali Lab Docker Desktop Kubernetes stack,
  namespace `zabbix` (PostgreSQL PVC `data-zabbix-postgres-0`, stateful Zabbix
  server, nginx web/API), reached at <http://127.0.0.1:8081>.
- Web UI `GET /` = HTTP 200; API `apiinfo.version` = `8.0.1`.
- Connector identity: connector-created Zabbix API token named
  `zabbix-acps-connector` for Admin; token stored only in
  `~/.config/zabbix-acps/env` (0600, outside this repository). No secret occurs
  in these evidence files.
- DSH 0.3.0-rc.5: Connectors tab (enabled experimental bundle) → Add MCP server
  → URL `http://127.0.0.1:8765/mcp`, name `zabbix-acps`, auth **无** (loopback
  principal `felix-dsh`, local role `administrator` set only in the server's
  0600 env file).

## Results

| Check | Result | Evidence |
|---|---|---|
| Connector status / Zabbix version | `zabbix.acps 0.1.0`, 32 capabilities, 232 API methods; Zabbix `8.0.1`; principal `felix-dsh`, role `administrator` | `live-results.json`, `mcp-http-live.txt` |
| Read capabilities (12 list tools; history/trend) | hosts=2, hostgroups=7, items=5, triggers=5, problems=1, events=1, templates=5, maintenances≥1, maps=1, dashboards=3, users=2, auditlog=5; history/trend successfully queried (0 values at that moment) | `live-run.txt` |
| API methods allowed to administrator | 229 of 232 (3 auth-control methods blocked by design) | `live-results.json` |
| RBAC viewer denial | `viewer` can read hosts but `event.acknowledge` raises `AuthorizationError`, reason `PERMISSION_DENIED`; no provider call | `live-run.txt`, audit ledger |
| Responder real write | Event 2 (`Linux: Zabbix agent is not available`): acknowledge + message → acknowledged=1; unacknowledge → restored to 0 | `live-results.json`, `audit-ledger.jsonl` |
| Operator real write | Created maintenance id **3** `zabbix-acps-live-verification-20261227-005611`, updated its description, listed it back (1 with hostgroups after the review fix) | `maintenance-state.json`, `live-results.json` |
| Audit chain | `zabbix.acps.audit.verify` → `ok=true`, `first_bad_seq=null`; 164 at the end of the live script, 171 in the frozen ledger copy after MCP checks | `audit-verify.txt`, `audit-ledger.jsonl` |
| Zabbix 8.0 field checks after review | host.list: 2/2 hosts with `hostgroups`; maintenance.list: 1/1 with `hostgroups`; map.list: 1/1 with `sysmapid=1`; empty `map_ids` no longer possible. | `live-results.json` `field_checks`, `mcp-http-live.txt` |
| DSH Test connection | **连接成功，共 32 个工具** | `dsh-connectors-test-success.jpg` |
| DSH real tool calls | `server_status` → 8.0.1; `whoami` → felix-dsh/administrator; `host_list` → 2 hosts; `audit_verify` ok; `wiki_search` user hits | `dsh-connector-tool-calls.json` |
| DSH persistence | profile patch contains `mcp-server-zabbix-acps` (`streamable-http`, `http://127.0.0.1:8765/mcp`) and switch is on | `dsh-connector-row.txt`, `dsh-connectors-zabbix-saved.jpg` |
| Persistence through restart | Probe host `kalilab-persistence-probe` hostid 10822 existed before all-stop and was present after all-start; the 2 GiB PostgreSQL PVC stayed Bound. The connector maintenance records (id 2/3) were created before/after that cycle, so persistence is evidenced by the probe host, not by those maintenance rows. | sibling Kali Lab delivery README and `all-start` evidence |

## Files

- `live-run.txt` — final successful `scripts/live_acceptance.py` run.
- `live-run-attempts.txt` — earlier attempts kept for honesty: first failed on
  Zabbix 8's changed maintenance field shape (`groupids` → `groups`), second
  succeeded after that fix, then the event-ack roundtrip was added. The final clean run in `live-run.txt` was re-executed at 00:56 after the code-review fixes (hostgroups, sysmapid, global limits, tighter RBAC).
- `live-results.json`, `maintenance-state.json` — machine-readable final run.
- `audit-ledger.jsonl` — sanitized copy of the local connector audit ledger
  (metadata and digests only; no payloads or credentials); `audit-verify.txt`.
- `mcp-http-live.txt` — live MCP HTTP/Streamable HTTP client result.
- `mcp-server.log` — live MCP server startup/listen log (a failed pre-import
  launch line precedes the successful start because the one-shot launcher was
  fixed to add `PYTHONPATH`; current screen session is `zabbix-acps-mcp`).
  The bridge was restarted after the review fixes and again after the final R1–R4 follow-ups (DSH reconnected; see `dsh-connector-tool-calls.json`); forged Host now returns 421
  and a foreign Origin returns 403 (automated tests assert this).
- `dsh-connectors-zabbix-saved.jpg`, `dsh-connectors-test-success.jpg` — DSH
  Connectors page showing the saved row with switch on and the Test connection
  result "32 个工具".
- `dsh-connector-tool-calls.json`, `dsh-connector-row.txt` — DSH-side proof.

## Reproduce

With the real stack up and the 0600 env file present:

```bash
PYTHONPATH=src .venv/bin/python scripts/live_acceptance.py
.venv/bin/python -m zabbix_acps audit verify --file docs/evidence/live/audit-ledger.jsonl
```

`scripts/live_acceptance.py` prints only counts/ids/status and never secrets.

## Kali Lab deployment + global controls (sibling delivery)

The Zabbix deployment and Kali Lab panel work live in
`../zabbix-kalilab-20261227/README.md` and `../docker-k8s-lab/` (sibling paths
outside this connector repository). Summary of verified facts from that
delivery:

- namespace `zabbix`: PostgreSQL StatefulSet + server + web Deployments, 3/3
  Running; Web/API at `http://127.0.0.1:8081`, trapper `127.0.0.1:10051`.
- Zabbix stack start/stop leaves the PVC/data; `kalilab-persistence-probe`
  (hostid 10822) survived the stop→start and all-stop→all-start cycles.
- Kali Lab control panel upgraded to v1.7.0 (build 8), with Zabbix card/view
  and **All managed services** panel: `Start all services` / `Stop all
  services`, APIs `/api/services/all-status`, `/api/services/start-all`,
  `/api/services/stop-all`, plus per-stack `/api/zabbix/status|start|stop`.
- Real all-stop: all six managed stacks (zabbix, acps, dsh, auto-ontology,
  deepflow, chatdev) reached stopped/0 Pods; all 19 PVCs preserved/Bound.
  A retry of idempotent all-stop returned ok=true (6 skipped).
- Real all-start on this 8 GiB node: **5/6** Running, chatdev skipped by the
  explicit memory preflight (needs 1664Mi + 64Mi safety; only 910Mi request
  headroom left after other stacks). All six together (4,204Mi requests) do not
  fit. Final restored baseline: zabbix, chatdev, auto-ontology, acps Running;
  dsh-source and deepflow stopped. Tests: 223/223 control-panel, 5/5 WebView
  regression.
