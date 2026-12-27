# Live acceptance — real Zabbix 8.0.1 (ACPs-only connector v0.2.0)

Date: 2026-12-27 (Asia/Shanghai). Separate from fixture/unit tests.

## Target

- Real Zabbix 8.0.1 deployed on the Kali Lab Docker Desktop Kubernetes stack,
  namespace `zabbix` (PostgreSQL PVC `data-zabbix-postgres-0`, stateful Zabbix
  server, nginx web/API), reached at <http://127.0.0.1:8081>.
- Web UI `GET /` = HTTP 200; API `apiinfo.version` = `8.0.1`.
- Connector identity: connector-created Zabbix API token named
  `zabbix-acps-connector` for Admin; token stored only in
  `~/.config/zabbix-acps/env` (0600, outside this repository). No secret occurs
  in these evidence files.
- The live connector is used through the ACPs-native core (`ZabbixService` /
  `CONNECTOR`). There is no MCP bridge or DSH connector row in v0.2.0.

## Results (final run after v0.2.0 MCP removal)

| Check | Result | Evidence |
|---|---|---|
| Connector status / Zabbix version | `zabbix.acps 0.2.0`, 32 capabilities, 232 API methods; Zabbix `8.0.1`; principal `felix-dsh`, role `administrator` | `live-results.json`, `live-run.txt` |
| Read capabilities | hosts=2 (with hostgroups), hostgroups=7, items=5, triggers=5, problems=1, events=1, templates=5, maintenances, maps=1 (sysmapid=1), dashboards=3, users=2, auditlog=5; history/trend queried successfully | `live-run.txt` |
| API methods allowed to administrator | 229 of 232 (3 auth-control methods blocked by design) | `live-results.json` |
| RBAC viewer denial | `viewer` can read hosts but `event.acknowledge` raises `AuthorizationError`, reason `PERMISSION_DENIED`; no provider call | `live-run.txt`, audit ledger |
| Responder real write | Event 2: acknowledge + message → acknowledged=1; unacknowledge → restored to 0 | `live-results.json`, `audit-ledger.jsonl` |
| Operator real write | Created, updated and listed back a maintenance window; hostgroups returned via `selectHostGroups` | `maintenance-state.json`, `live-results.json` |
| Audit chain | `zabbix.acps.audit.verify` → `ok=true`, `first_bad_seq=null`; 200 at the end of the live run; 201 in the frozen ledger copy (`audit-verify.txt`) | `audit-verify.txt`, `audit-ledger.jsonl` |
| Persistence through restart | Probe host `kalilab-persistence-probe` hostid 10822 existed before all-stop and was present after all-start; the 2 GiB PostgreSQL PVC stayed Bound. Maintenance records were created before/after the cycle, so persistence is evidenced by the probe host. | sibling Kali Lab delivery README and `all-start` evidence |

## Files

- `live-run.txt` — final successful `scripts/live_acceptance.py` run on v0.2.0.
- `live-run-attempts.txt` — earlier attempts (history of Zabbix 8 field fixes).
- `live-results.json`, `maintenance-state.json` — machine-readable final run.
- `audit-ledger.jsonl` — frozen copy of the connector audit ledger
  (metadata and digests only; no payloads or credentials); `audit-verify.txt`.
- `../archive/mcp-bridge-v0.1.0/` — historical DSH/MCP evidence and v0.1 review,
  retained for provenance only; not active code or claims.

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
outside this connector repository). Verified facts from that delivery:

- namespace `zabbix`: PostgreSQL StatefulSet + server + web Deployments, 3/3
  Running; Web/API at `http://127.0.0.1:8081`, trapper `127.0.0.1:10051`.
- Zabbix stack start/stop leaves the PVC/data; `kalilab-persistence-probe`
  (hostid 10822) survived stop→start and all-stop→all-start cycles.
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
  fit. Tests: 223/223 control-panel, 5/5 WebView regression.
- Final stack state at the last check: zabbix, auto-ontology, chatdev running;
  dsh-source, deepflow, acps stopped.
