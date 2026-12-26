# zhangruiyi-felix-acps-connector-zabbix

GitHub: <https://github.com/Ruiyi-Zhang-BUPT/zhangruiyi-felix-acps-connector-zabbix>

An independent, ACPs-native Zabbix capability provider with four-role RBAC,
hash-chained audit, a pinned full Zabbix 8.0 API catalog and a searchable
technical/user wiki. A thin MCP bridge makes the same governed capabilities
available in DeepSeek Harness (DSH) Connectors.

- **Connector id:** `zabbix.acps` · **version:** `0.1.0`
- **Manifest:** [`acps-connector.json`](acps-connector.json) (schema `acps-r-connector/v0.2`)
- **ACPs entrypoint:** `zabbix_acps.connector:CONNECTOR`
- **Capabilities:** 32 curated task capabilities + access to all 232 Zabbix 8.0 API methods through a validated pass-through
- **MCP tools:** the same 32 capabilities, as `zabbix_acps_*` tools, over stdio or Streamable HTTP at `/mcp`
- **Live test target:** Zabbix 8.0.1 deployed on Kali Lab local Kubernetes, `http://127.0.0.1:8081/`

> **Update to the "no official Zabbix MCP" premise.** The pinned
> `zabbix/zabbix-docker` 8.0 tree now includes an official
> `zabbix/zabbix-mcp-server` image (per-request Zabbix API token; tool allow/deny
> rules; default write tools for problems/maintenance). It is a useful token
> pass-through, but it is not an ACPs-R connector and has no connector-side 4A
> ledger, static RBAC role matrix or bundled wiki. This project keeps the
> independent, reforming connector scope and records the finding in
> [`docs/research.md`](docs/research.md).

## Why this connector

Existing Zabbix MCP implementations either expose hundreds of tools, a raw
generic API, or a read-only subset. This connector separates the concerns:

- **One governed core** (`zabbix_acps.service.ZabbixService`) owns validation,
  authentication, RBAC, provider access, audit and wiki lookup.
- **ACPs-native surface** (`acps-connector.json` + `CONNECTOR`) is the primary
  contract and can be imported by an ACPs-R runtime after adding the new id to
  its allowlist (see [`docs/acps-r-runtime-integration.md`](docs/acps-r-runtime-integration.md)
  and `patches/acps-refactored-add-zabbix-connector.patch`).
- **MCP bridge** for DSH is a transport adapter only. It adds no policy rules.

## 4A and RBAC

| Permission | viewer | responder | operator | administrator |
|---|:---:|:---:|:---:|:---:|
| status.read, wiki.read, policy.read, api.read, monitor.read | ✓ | ✓ | ✓ | ✓ |
| incident.respond (`event.acknowledge`) |  | ✓ | ✓ | ✓ |
| monitor.write (explicit allowlist: host/group/interface/item/trigger/graph/maintenance/template/dashboard/map/service/SLA configuration plus their prototypes and supporting lookup tables) |  |  | ✓ | ✓ |
| admin.read, admin.write, audit.read (users, roles, tokens, settings, audit logs, alert recipients, global macros, media types, scripts, actions, proxies, HTTP tests, discovery, history clearing) |  |  |  | ✓ |

- **Account:** named principals with a role and SHA-256 token digest (no plaintext
  token at rest). Zabbix accounts remain managed in Zabbix.
- **Authentication:** inbound loopback-local principal (127.0.0.1, stdio or
  in-process ACPs) or Bearer token verified in constant time against a digest.
  Outbound: Zabbix API token or cached `user.login` session token.
- **Authorization:** deny-by-default RBAC by role/permission; every API method is
  classified; unknown methods and three authentication-control methods are
  refused before any HTTP request. Sensitive read objects (alert, usermacro,
  mediatype, proxy, httptest) require administrator in `api.call`; their curated
  tools remain available with minimised projections. Writes to actions, media
  types, reports, scripts, global macros, proxies, discovery and history are
  administrator-only. Zabbix's own user/role/group permissions remain an
  independent second gate. See ADR 0004.
- **Audit:** every outcome (`allow`/`deny`/`error`) appends to a SHA-256
  hash-chained JSONL ledger. Records store parameter/result digests only, never
  raw payloads or secrets. Verify with `zabbix-acps audit verify --file PATH`.

A non-loopback MCP HTTP bind is refused unless `ZABBIX_ACPS_AUTH_MODE=bearer`. The
MCP Streamable HTTP transport enables DNS-rebinding protection: loopback binds
accept only loopback Host values (`127.0.0.1`, `localhost`, `[::1]` with the
configured port) and only matching loopback Origins.
The default local role is `viewer`; set `ZABBIX_ACPS_LOCAL_ROLE=administrator`
explicitly for the local owner scenario (used for the live DSH acceptance).

## Capabilities

### Governance, wiki and API discovery (9)

`zabbix.acps.server.status`, `whoami`, `policy.describe`, `audit.recent`,
`audit.verify`, `api.methods`, `api.call`, `wiki.search`, `wiki.read`.

### Monitoring reads (19)

`host.list`, `hostgroup.list`, `item.list`, `history.get`, `trend.get`,
`trigger.list`, `problem.list`, `event.list`, `alert.list`, `template.list`,
`maintenance.list`, `map.list`, `graph.list`, `dashboard.list`, `proxy.list`,
`service.list`, `sla.list`, `user.list` (admin), `auditlog.list` (admin).

### Actions (4)

`event.acknowledge` (responder), `maintenance.create`, `maintenance.update`,
`maintenance.delete` (operator). Full writes beyond these use `api.call` under
the same RBAC classification.

`api.methods` returns only methods allowed for the current role.
`api.call` accepts any of the 232 pinned Zabbix 8.0 methods, rejects unknown or
blocked methods with `ConnectorInputError`, and maps each method to a
permission atom. All inputs are validated against the JSON Schema in the
manifest before any Zabbix request.

## Run it

Requirements: Python 3.12+, network access only to the configured Zabbix API.
The core and HTTP client are standard-library only; the MCP bridge uses the
official `mcp` Python SDK.

```bash
cd zhangruiyi-felix-acps-connector-zabbix
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[test]"
```

Set configuration in the environment (or a 0600 env file your launcher reads):

| Variable | Required | Meaning |
|---|:---:|---|
| `ZABBIX_API_URL` | yes | `.../api_jsonrpc.php` endpoint; HTTPS required except loopback. An origin alone is normalized to `/api_jsonrpc.php`. |
| `ZABBIX_API_TOKEN` | one auth mode | Zabbix API token, sent as `Authorization: Bearer`. |
| `ZABBIX_USERNAME`, `ZABBIX_PASSWORD` | one auth mode | Alternative to token; `user.login` session is cached in memory. |
| `ZABBIX_ACPS_AUDIT_FILE` | no | Default `~/.local/state/zabbix-acps/audit.jsonl` (created 0600). |
| `ZABBIX_ACPS_LOCAL_ROLE` | no | `viewer` (default), `responder`, `operator`, `administrator`. |
| `ZABBIX_ACPS_AUTH_MODE` | no | `loopback` (default) or `bearer`. |
| `ZABBIX_ACPS_PRINCIPALS_JSON` / `_FILE` | bearer | List of `{name, role, token_sha256}`; generate a digest with `zabbix-acps token-hash`. |
| `ZABBIX_ACPS_TIMEOUT_SECONDS` | no | Request timeout, default 20. |
| `ZABBIX_TLS_VERIFY`, `ZABBIX_CA_BUNDLE` | no | TLS verification options. |

### MCP for DSH

```bash
# env file example lives at ~/.config/zabbix-acps/env (0600, not in git)
./scripts/run_mcp.sh
# or explicitly:
.venv/bin/python -m zabbix_acps serve --transport streamable-http --host 127.0.0.1 --port 8765
```

Then in DSH **Plugins → Connectors → Add MCP server** (or **连接器 → 添加 MCP 服务器**):
choose **URL**, enter `http://127.0.0.1:8765/mcp`, name it, and save. The manager
creates an `mcp-server-<name>` row. Click **Test connection** to list the 32
tools. A normal invoke result is JSON text with `trace_id`.

```bash
# terminal smoke tests without an MCP client
.venv/bin/python -m zabbix_acps call zabbix.acps.server.status
.venv/bin/python -m zabbix_acps call zabbix.acps.host.list '{"limit":5}'
.venv/bin/python -m zabbix_acps audit verify --file "$ZABBIX_ACPS_AUDIT_FILE"
```

MCP tool names are `zabbix_acps_` plus the capability suffix: for example
`zabbix_acps_whoami`, `zabbix_acps_problem_list`, `zabbix_acps_api_call`.
The MCP `tools/list` uses exactly the JSON Schemas from the manifest.

### ACPs-R runtime integration

Apply `patches/acps-refactored-add-zabbix-connector.patch` to a checkout of
acps-refactored (one allowlist addition for the new sixteenth connector id),
then set `ACPS_CONNECTOR_SPECS=<repo>/acps-connector.json` and start the
runtime. Details: [`docs/acps-r-runtime-integration.md`](docs/acps-r-runtime-integration.md).

## Wiki

The connector bundles two searchable spaces under `src/zabbix_acps/wiki/`:

- **user** – getting started, incident triage, maintenance windows, host/item
  inventory, history/trends, API pass-through.
- **tech** – architecture, 4A/RBAC, API catalog, audit ledger, security/secrets,
  MCP bridge, Kali Lab deployment.

Use `zabbix_acps_wiki_search` and `zabbix_acps_wiki_read`. Read receives a path
from search; traversal and non-`.md` paths are refused.

## Real acceptance

Live evidence is under [`docs/evidence/live/`](docs/evidence/live/) and is kept
separate from fixture results. The test target is the Kali Lab Kubernetes stack
(`zabbix` namespace) deployed by the parallel Kali Lab work: Web/API at
`http://127.0.0.1:8081`, Zabbix 8.0.1, PostgreSQL PVC data persisted across
stop/start. Credentials live only in a 0600 file outside this repository.

```bash
# unit + fixture + MCP integration suite (no live Zabbix needed)
PYTHONPATH=src:<acps-refactored>/src .venv/bin/python -m pytest -o addopts= -q
```

TDD trace: [`docs/evidence/red.txt`](docs/evidence/red.txt) (tests precede
implementation) and [`docs/evidence/green.txt`](docs/evidence/green.txt) (122 passed at the final recorded run). Code-review record:
[`docs/evidence/code-review.md`](docs/evidence/code-review.md).

## Repository map

| Path | Purpose |
|---|---|
| `acps-connector.json` | Generated ACPs-R manifest (32 capabilities). |
| `src/zabbix_acps/` | Settings, client, auth, RBAC, audit, validator, wiki, service, ACPs connector, MCP bridge, CLI. |
| `src/zabbix_acps/data/api_methods_8.0.json` | Pinned 232-method Zabbix 8.0 catalog with provenance. |
| `src/zabbix_acps/wiki/{user,tech}/` | Bundled wiki pages. |
| `docs/spec.md`, `docs/tickets/`, `docs/adr/` | Specification, vertical tickets, architecture decisions. |
| `docs/research.md`, `GLOSSARY.md` | Primary-source research, vocabulary. |
| `docs/evidence/` | TDD red/green, review, live evidence. |
| `patches/` | Explicit acps-refactored id allowlist patch. |
| `.agents/skills/`, `skills-lock.json` | Matt Pocock project skills (User-invoked flow, pinned). |
| `scripts/build_manifest.py`, `scripts/run_mcp.sh` | Manifest regeneration and launcher. |
| `references/` | Local pinned source snapshots (gitignored; see research notes). |

## Boundaries

- Local hash-chained ledger is tamper-evident (detects edits, gaps, broken links
  and malformed records), not an immutable external store. Tail truncation and a
  full chain rewrite with recomputed hashes cannot be detected locally.
- `api.call` passes parameters raw to Zabbix for administrators. It is not a
  field-level DLP layer; curated tools provide the minimised projections for
  viewers. The ACPs-R runtime may add its own consent/data-class policy on top.
- The MCP HTTP listener validates Host/Origin for DNS-rebinding protection and
  binds loopback by default; a non-loopback bind requires bearer mode.
- Fine-grained per-host-group scoping in the connector is delegated to Zabbix's
  user/role/group permissions in v1; connector RBAC is role/capability-level.
- One Zabbix endpoint per connector instance; run another instance for another
  server. No OAuth authorization server, multi-tenant router, admin portal or
  PDF report generator (see initMAX for that scope).
- The API catalog is pinned to 8.0; newer methods stay blocked until the catalog
  is refreshed and reviewed. Zabbix 8.0.1 is the live-tested version.
- Loopback-local authentication is intended for a single-user workstation; use
  bearer principals for any multi-client or non-loopback deployment.
- Credentials, tokens and raw API payloads must not be pasted into reports or
  committed.

## License and sources

Apache-2.0 for this repository's code. Upstream projects referenced for
research keep their own licences (Zabbix AGPL-3.0 for 7.0+; reference MCP
projects have their own AGPL/GPL/MIT licences and are not vendored). See
[`NOTICE`](NOTICE) and [`docs/research.md`](docs/research.md) for source pins.

## Live acceptance details

See [`docs/evidence/live/README.md`](docs/evidence/live/README.md): real Zabbix 8.0.1 reads, RBAC denial, event acknowledge roundtrip, maintenance write, audit verification, the DSH Connectors screenshots and the DSH tool-call results. Kali Lab deployment/all-services evidence is in the sibling `../zabbix-kalilab-20261227/README.md`.
