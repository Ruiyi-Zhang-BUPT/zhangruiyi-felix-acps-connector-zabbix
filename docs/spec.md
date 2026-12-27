# Spec: zhangruiyi-felix-acps-connector-zabbix

Status: v0.2.0, accepted and implemented, ACPs-native only.

## Problem Statement

Zabbix is a mature monitoring server, but its JSON-RPC API is designed for UI and
integration programmers, not for governed agent use. A safe agent-facing
connector must cover Zabbix's API, enforce 4A and RBAC, expose audit evidence
and bundle searchable user/technical documentation. The interface must be the
ACPs protocol family, not MCP.

The user also requires the Zabbix source to be published under a fork from the
official `zabbix/zabbix` repository, with the origin, upstream commit and
self-developed ACPs adaptation made clear.

## Solution

The project delivers:

1. **One governed core** `zabbix_acps.service.ZabbixService` containing input
   validation, RBAC, Zabbix JSON-RPC access, audit and wiki retrieval.
2. **One ACPs-native surface**: `acps-connector.json` (connector id
   `zabbix.acps`, schema `acps-r-connector/v0.2`) and `CONNECTOR`
   (`capabilities()`, `invoke()`). The runtime loads it via
   `ACPS_CONNECTOR_SPECS` after adding the id to the acps-refactored allowlist
   with the supplied patch.
3. **No MCP**: version 0.2.0 has no MCP server, command, dependency, listener,
   tests or DSH connector row. The earlier compatibility bridge is archived
   under `docs/archive/mcp-bridge-v0.1.0/` as historical evidence.
4. **Zabbix API coverage**: 32 curated schema-validated capabilities and a
   validated pass-through covering the 232 Zabbix 8.0 API methods in the pinned
   catalog (including `apiinfo.version`).
5. **4A/RBAC**: local or bearer inbound identity, outbound API token or session
   authentication, four deny-by-default roles and a SHA-256 hash-chained audit
   ledger that records decisions but not raw payloads or secrets.
6. **Two-space wiki**: `tech` and `user` pages, searchable through the
   connector.
7. **A real GitHub fork of official Zabbix** (`Ruiyi-Zhang-BUPT/zabbix`) with
   the connector package under `acps/` and `ACPS_FORK.md` provenance.
8. **Live acceptance** on the real Zabbix 8.0.1 deployed on Kali Lab Kubernetes.

## Capabilities (32)

Governance and discovery (9): `zabbix.acps.server.status`, `whoami`,
`policy.describe`, `audit.recent`, `audit.verify`, `api.methods`, `api.call`,
`wiki.search`, `wiki.read`.

Monitoring reads (19): `host.list`, `hostgroup.list`, `item.list`,
`history.get`, `trend.get`, `trigger.list`, `problem.list`, `event.list`,
`alert.list`, `template.list`, `maintenance.list`, `map.list`, `graph.list`,
`dashboard.list`, `proxy.list`, `service.list`, `sla.list`, `user.list`
(admin), `auditlog.list` (admin).

Actions (4): `event.acknowledge` (responder), `maintenance.create`,
`maintenance.update`, `maintenance.delete` (operator).

## RBAC roles

| Permission | viewer | responder | operator | administrator |
|---|:---:|:---:|:---:|:---:|
| status.read, wiki.read, policy.read, api.read, monitor.read | ✓ | ✓ | ✓ | ✓ |
| incident.respond (`event.acknowledge`) |  | ✓ | ✓ | ✓ |
| monitor.write (explicit monitoring-config object allowlist; ADR 0004) |  |  | ✓ | ✓ |
| admin.read / admin.write / audit.read (sensitive alert/macro/media/proxy/httptest reads; actions, scripts, global macros, proxies, discovery, history clearing, users/settings/tokens/audit) |  |  |  | ✓ |

- Inbound: loopback-local principal or Bearer token; bearer mode required for
  any non-loopback use. Default local role is `viewer`.
- Outbound: Zabbix API token or username/password session; secrets only from
  environment and never returned or audited.
- ACPs-R runtime handles its own consent/purpose/data-class policy; connector
  RBAC adds another gate and cannot widen Zabbix's own role/group permissions.

## User stories

1. As an agent, I can read server status, my principal and RBAC policy.
2. As a viewer, I can list hosts/groups/items/triggers/problems/events/alerts/
   templates/maintenance/maps/graphs/dashboards/proxies/services/SLAs and read
   history and trends.
3. As a responder, I can acknowledge/unacknowledge events and add messages.
4. As an operator, I can create/update/delete maintenance windows and edit
   allowlisted monitoring configuration through `api.call`.
5. As an administrator, I can read users and Zabbix audit logs, call
   administrative APIs, read the connector audit ledger, and use the raw
   pass-through for all 232 methods that are not explicitly blocked.
6. As an auditor, I can verify the hash chain and detect edits and broken links.
7. As an agent, I can search and read the bundled user and tech wiki.
8. As an ACPs-R runtime operator, I can load the manifest via
   `ACPS_CONNECTOR_SPECS` and see 32 capabilities with origin `zabbix.acps`.
9. As a maintainer, I can see the official Zabbix fork and the adaptation
   provenance without mistaking the project for an original monitoring server.

## Implementation decisions

- Python 3.12+; core and HTTP client use only standard library; no runtime
  dependency (the MCP dependency was removed in 0.2.0).
- Zabbix endpoint must end in `/api_jsonrpc.php`; HTTPS required unless loopback.
- JSON-RPC client: sequential ids, 20s default timeout, 4 MB response cap,
  redirects refused, secrets redacted from errors, API-token or cached login
  session.
- Strict JSON-schema subset validation is applied before any provider call.
- `acps-connector.json` is generated from `catalog.py`; tests assert it equals
  `CONNECTOR.capabilities()`.
- API method catalog pinned to 8.0 and upstream commit
  `5e24c5c12442a29eeedc7e09259284b983e87a5b`; 232 methods including
  `apiinfo.version`.
- RBAC: viewer → common reads; responder adds incident.respond; operator adds
  monitor.write for an explicit object allowlist; administrator adds admin and
  audit permissions. Unknown writes default to administrator.
- Audit: append-only JSONL with `prev_hash`/`hash`, locked reads and appends,
  0600 file, digest-only payload/result. Local-chain limitations are documented
  (full rewrite / tail truncation are not locally detectable).
- Wiki: Markdown under `src/zabbix_acps/wiki/{user,tech}` with search and path
  safe read.
- No MCP/A2A surface; ADR 0005. Fork provenance: `ACPS_FORK.md` in the fork and
  the README "Project origin" section.

## Acceptance criteria

- Unit/fixture suite green with ACPs-only dependency set (no `mcp` import).
- Manifest shape valid; 32 capabilities; version 0.2.0; runtime loader accepts it
  after in-memory allowlist extension (and the standalone patch applies cleanly).
- No MCP file, dependency, CLI command, listener or DSH row remains active.
- Live Zabbix 8.0.1: reads, RBAC denial, event acknowledge roundtrip,
  maintenance write and audit verification succeed; persistence probe host
  survives stop/start.
- GitHub: standalone connector updated and pushed; actual fork of
  `zabbix/zabbix` exists with `isFork=true`, parent link, provenance docs and
  ACPs adaptation; no secrets committed.
- Review record for v0.1.0 preserved in archive; v0.2.0 removal verified by tests
  and a v0.2.0 evidence note.

## Out of scope

- MCP/A2A bridges, DSH Connectors usage.
- Reverse-proxy TLS termination, OAuth authorization server, external IdP.
- Multi-server routing in one process; fine-grained per-host local scoping.
- Replacing Zabbix's own RBAC; admin portal or PDF reports.
- Modifying upstream Zabbix PHP/C server code (the fork keeps upstream tree and
  adds the ACPs adaptation package under `acps/`).

## Testing decisions

- Fixture JSON-RPC server verifies request shapes, auth headers, errors, timeouts,
  limits, redirect refusal and RBAC; no live secrets.
- A regression suite (`test_review_fixes.py`) pins Zabbix 8.0 field names:
  `selectHostGroups`, `sysmapids/sysmapid`, `time_till`, maintenance `groups` /
  `hosts`, global history limit, tightened classification, etc.
- ACPs-only guard tests assert no `mcp` dependency/command/source.
- Live evidence is separate under `docs/evidence/live/`.
