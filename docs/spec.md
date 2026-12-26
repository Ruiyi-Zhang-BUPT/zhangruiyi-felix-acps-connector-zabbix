# Spec: zhangruiyi-felix-acps-connector-zabbix

Status: accepted and implemented, v0.1.0.

## Problem Statement

Zabbix is a mature monitoring server, but its JSON-RPC API is designed for UI and integration programmers, not for governed agent use. The popular Zabbix MCP implementations either expose hundreds of tools, a raw generic API with little policy, or a read-only subset. None provides an ACPs-native manifest plus 4A (Account, Authentication, Authorization, Audit), a role/permission boundary, a searchable technical and user wiki, and a concrete DSH Connectors acceptance path. The user additionally asked for the connector to run against a real Zabbix deployed on the Kali Lab Kubernetes stack.

## Solution

Build the independent repo `zhangruiyi-felix-acps-connector-zabbix` with:

1. **One governed core** `zabbix_acps.service.ZabbixService` containing validation, RBAC, Zabbix JSON-RPC access, audit and wiki retrieval.
2. **Native ACPs surface**: `acps-connector.json` (connector id `zabbix.acps`, schema `acps-r-connector/v0.2`) and `CONNECTOR` (`capabilities()`, `invoke()`), plus an explicit acps-refactored registry patch for the 16th connector id.
3. **MCP compatibility bridge**: stdio and Streamable HTTP MCP server for DSH Connectors. Every MCP tool maps 1:1 to a capability and goes through the same core.
4. **Zabbix API coverage**: 32 curated, schema-validated task capabilities and a validated pass-through covering the 232 Zabbix 8.0 API methods in a pinned catalog.
5. **4A / RBAC**: local or bearer inbound identity, outbound API token or session authentication, four deny-by-default roles, and a SHA-256 hash-chained audit ledger that records decisions but not raw payloads or secrets.
6. **Two-space wiki**: `tech` pages for builders and `user` pages for agent operators, searchable through the connector.
7. **Real acceptance**: on the Kali Lab K8s deployment, exercise read, write, RBAC denial, audit verification, wiki, and the DSH Connectors page.

## Capabilities (v0.1.0; 32 total)

### Governance and discovery (9)

`zabbix.acps.server.status`, `zabbix.acps.whoami`, `zabbix.acps.policy.describe`, `zabbix.acps.audit.recent`, `zabbix.acps.audit.verify`, `zabbix.acps.api.methods`, `zabbix.acps.api.call`, `zabbix.acps.wiki.search`, `zabbix.acps.wiki.read`.

### Monitoring reads (19)

`host.list`, `hostgroup.list`, `item.list`, `history.get`, `trend.get`, `trigger.list`, `problem.list`, `event.list`, `alert.list`, `template.list`, `maintenance.list`, `map.list`, `graph.list`, `dashboard.list`, `proxy.list`, `service.list`, `sla.list`, `user.list`, `auditlog.list` (all prefixed `zabbix.acps.`).

### Actions (4)

`zabbix.acps.event.acknowledge`, `zabbix.acps.maintenance.create`, `zabbix.acps.maintenance.update`, `zabbix.acps.maintenance.delete`.

## RBAC roles

| Permission | viewer | responder | operator | administrator |
|---|:---:|:---:|:---:|:---:|
| status.read, wiki.read, policy.read, api.read, monitor.read | ✓ | ✓ | ✓ | ✓ |
| incident.respond (event.acknowledge) |  | ✓ | ✓ | ✓ |
| monitor.write (explicit monitoring-configuration object allowlist; see ADR 0004) |  |  | ✓ | ✓ |
| admin.read / admin.write / audit.read (incl. sensitive alert/macro/media/proxy/httptest reads via API pass-through; actions, scripts, global macros, proxies, discovery, history clearing) |  |  |  | ✓ |

- Default local principal: `local`, role from `ZABBIX_ACPS_LOCAL_ROLE` (default `viewer`). DSH acceptance sets role `administrator` explicitly.
- Bearer mode: `Authorization: Bearer <token>`; compare fixed-time against SHA-256 digests loaded from a 0600 principals file or `ZABBIX_ACPS_PRINCIPALS_JSON`.
- Non-loopback HTTP binding is refused unless bearer mode is configured.
- Connector RBAC narrows only; the outbound Zabbix user's own role and host-group permissions are still enforced by Zabbix.

## User stories

1. As an agent, I can discover the connector's status, my principal, my role and permissions without guessing.
2. As a viewer, I can list hosts/groups/items/triggers/problems/events/alerts/templates/maintenance/maps/graphs/dashboards/proxies/services/SLAs and read history and trends.
3. As a responder, I can acknowledge or unacknowledge events and add a message; as a viewer I cannot.
4. As an operator, I can create, update and delete maintenance windows, and create/update hosts through the API pass-through.
5. As an administrator, I can read users and the Zabbix audit log, call account/configuration APIs and read my connector audit ledger.
6. As any authenticated caller, I can call any of the 232 pinned API methods only when my role permits its permission class; unknown or blocked auth-control methods never leave the process.
7. As a caller, I get a clear `AuthorizationError` with reason code when RBAC denies, and that denial is recorded in the audit chain.
8. As an auditor, I can verify the hash chain and see a tampered record.
9. As an agent, I can search the bundled user and tech wiki for task guidance and read a page.
10. As the DSH user, I can add the connector on the Connectors page via Streamable HTTP, see its tools, and run at least one real call against Zabbix.
11. As an operator of the Kali Lab, I can stop and start the Zabbix stack and all managed stacks with the new controls while PVCs survive.
12. As a maintainer, I can inspect pinned sources, ADRs, red/green evidence and code-review reports.

## Implementation decisions

- Python 3.12+, standard library for the core and HTTP client; MCP Python SDK only for the MCP bridge.
- Zabbix URL: HTTPS required unless loopback HTTP for local lab; no URL credentials. `ZABBIX_API_URL` must point to `/api_jsonrpc.php` (the client appends it only when given origin path? see README; in v1 the URL is used as given).
- Authentication env: `ZABBIX_API_TOKEN` takes precedence; otherwise `ZABBIX_USERNAME` + `ZABBIX_PASSWORD` uses `user.login` and caches the session in memory. Secrets never returned, logged or audited.
- API client uses a JSON-RPC id sequence, 20 s timeout, 4 MB response cap, no redirect following, and maps transport errors to `ConnectorError`. Zabbix API errors carry the provider code/message.
- Strict schema validation is applied before any provider call. IDs are numeric strings; limits are bounded; unknown fields are refused.
- Audit path `ZABBIX_ACPS_AUDIT_FILE` (default `~/.local/state/zabbix-acps/audit.jsonl`, 0600). Each line holds seq, ts, principal, role, capability, decision, reason, params_digest, result_digest, duration_ms, trace_id, prev_hash, hash. The digest is over canonical JSON of the record without `hash`. `verify` detects content edits, broken prev links, sequence gaps and malformed lines.
- Capability metadata lives in code; `acps-connector.json` is generated by `scripts/build_manifest.py` from the same data so they cannot drift. Tests assert byte/JSON equality after canonical sorting.
- The API method catalog is pinned to 8.0 with a provenance header; method permission classes are deterministic and unit-tested.
- Wiki is static Markdown under `src/zabbix_acps/wiki/{tech,user}` and indexed by headings; the wiki tools only read bundled pages.
- MCP tool names replace dots with underscores (`zabbix_acps_host_list`), because MCP tool names should be portable identifiers. `tools/list` uses the manifest descriptions/schemas; the MCP bridge requires the same inbound auth context in bearer mode.

## Acceptance criteria

- Unit and fixture tests green; full suite (no skips required for core) covering manifest validation, auth, RBAC, validation, API client, curated reads, writes, audit tamper, wiki, MCP list/call.
- Live Zabbix 8.0 on Kali Lab: `apiinfo.version` non-empty; login via configured credentials succeeds; `host.list`, `problem.list`, `api.methods`, a write (maintenance lifecycle and event acknowledge if a problem exists), viewer denial, operator allowed, admin read and audit verification; `audit verify` returns ok; probe host persists across stack stop/start.
- DSH: connector row visible on Connectors page; probe/test connection reports tools; `zabbix_acps_whoami` and `zabbix_acps_server_status` produce real Zabbix version; one read against real data.
- Repository pushed to GitHub with README, research, spec, tickets, ADRs, evidence, license.
- Known limits documented: no per-host-group local scoping; local loopback trust; pinned 8.0 catalog; not a compliance certification; exact Zabbix RBAC outbound.

## Out of scope

- Reverse proxy TLS termination, OAuth authorization server, external identity providers.
- Multi-server routing in one process (one configured Zabbix per connector instance; use separate rows for more).
- Replacing Zabbix's role/group permission system.
- Full admin portal or PDF reports (see initMAX for that scope).
- Full upstream `zabbix/zabbix` git checkout (2+ GB; API snapshot instead) and CI publishing to PyPI.

## Testing decisions

- Tests use a local `http.server` JSON-RPC fixture that asserts request method, JSON-RPC version/id, Authorization header, and returns provider-shaped results. No mocks of internal functions.
- A separate unit test validates the manifest fields against the published ACPs-R field set and — when `acps_refactored` is on PYTHONPATH — loads it after adding the id to the in-memory allowlist (the registry patch simulates the upstream extension).
- TDD red run is saved before implementation; green run follows.
- Live evidence is separate under `docs/evidence/live/` and clearly labelled; fixture success never counts as live success.
