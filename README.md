# zhangruiyi-felix-acps-connector-zabbix

**ACPs-native Zabbix connection, 4A/RBAC governance, audit, wiki and a pinned full
Zabbix 8.0 API catalog. No MCP.**

- **Standalone connector:** [Ruiyi-Zhang-BUPT/zhangruiyi-felix-acps-connector-zabbix](https://github.com/Ruiyi-Zhang-BUPT/zhangruiyi-felix-acps-connector-zabbix)
- **Official upstream fork (ACPs adaptation):** [Ruiyi-Zhang-BUPT/zabbix](https://github.com/Ruiyi-Zhang-BUPT/zabbix) — a GitHub fork of [zabbix/zabbix](https://github.com/zabbix/zabbix), forked from `master` at `5e24c5c12442a29eeedc7e09259284b983e87a5b`; adaptation commit `07c8772a72a02cae1642c7ee1b4d74efc8839bbc`
- **Connector id:** `zabbix.acps` · **version:** `0.2.0`
- **Manifest:** [`acps-connector.json`](acps-connector.json) (`acps-r-connector/v0.2`)
- **ACPs entrypoint:** `zabbix_acps.connector:CONNECTOR`
- **Capabilities:** 32 curated task capabilities + validated access to all 232 Zabbix 8.0 API methods
- **Import path:** `src/zabbix_acps/` (pure standard library; zero runtime dependencies)

## Project origin and the ACPs fork

This project adapts the official **Zabbix** server to the **ACPs protocol family**
as a self-developed ACPs-native ability server. The upstream code base is
Zabbix, not a new monitoring server: it stays the source of truth for the Zabbix
core, API and documentation.

- Official upstream: <https://github.com/zabbix/zabbix> (AGPL-3.0).
- Our actual GitHub fork: <https://github.com/Ruiyi-Zhang-BUPT/zabbix>. GitHub
  records its parent as `zabbix/zabbix`; the fork contains the untouched
  upstream tree plus the ACPs adaptation under `acps/` and `ACPS_FORK.md`.
- Fork base commit: `5e24c5c12442a29eeedc7e09259284b983e87a5b`. The fork branch
  is based on upstream `master`; see `ACPS_FORK.md` at the fork root.
- The standalone connector repository (this repo) is packaged into the fork as
  `acps/`; it was published independently here first.
- Additions in the fork are AGPL-3.0-compatible with the upstream project; this
  standalone connector repo is Apache-2.0. Both preserve upstream notices and
  provenance.

### No MCP

Version **0.2.0** is ACPs-native only. The earlier v0.1.0 MCP compatibility
bridge (stdio/Streamable HTTP for DSH) was removed because the final ACPs
adaptation must not use MCP: MCP adds a second protocol surface, extra
dependency and deployment listener outside the ACPs contract. This repo now
has:

- **no `mcp` dependency** in `pyproject.toml` (runtime dependencies are empty);
- **no MCP server, MCP command or HTTP listener**;
- **no MCP/DSH connector row** on the machine;
- one contract only: `acps-connector.json` + `CONNECTOR.capabilities()` / `CONNECTOR.invoke()`.

The v0.1.0 bridge files are kept only in
[`docs/archive/mcp-bridge-v0.1.0/`](docs/archive/mcp-bridge-v0.1.0/README.md) for
history, with the decision in [ADR 0005](docs/adr/0005-acps-only-remove-mcp.md).

## Why this connector

Existing Zabbix integrations either expose hundreds of tools, a raw generic API
or a read-only subset. This connector separates four concerns:

- **One governed core** (`zabbix_acps.service.ZabbixService`) owns input
  validation, authentication, RBAC, provider access, audit and wiki lookup.
- **ACPs-native surface** (`acps-connector.json` + `CONNECTOR`), loaded by the
  ACPs-R runtime through `ACPS_CONNECTOR_SPECS`.
- **4A + RBAC** (Account, Authentication, Authorization, Audit) independent of,
  and narrower than, the outbound Zabbix identity.
- **Searchable wiki** split into technical and user spaces, bundled with the
  connector and exposed as capabilities.

## 4A and RBAC

| Permission | viewer | responder | operator | administrator |
|---|:---:|:---:|:---:|:---:|
| status.read, wiki.read, policy.read, api.read, monitor.read | ✓ | ✓ | ✓ | ✓ |
| incident.respond (`event.acknowledge`) |  | ✓ | ✓ | ✓ |
| monitor.write (explicit allowlist: host/group/interface/item/trigger/graph/maintenance/template/dashboard/map/service/SLA configuration and their supporting lookup objects) |  |  | ✓ | ✓ |
| admin.read, admin.write, audit.read (users, roles, tokens, settings, audit logs, alert recipients, global macros, actions, scripts, proxies, HTTP tests, discovery, history clearing) |  |  |  | ✓ |

- **Account:** named principals with a role and SHA-256 token digest. No
  plaintext token at rest. Zabbix accounts remain managed in Zabbix.
- **Authentication:** inbound loopback-local principal or Bearer token (constant
  time digest compare). Outbound: Zabbix API token or cached `user.login`
  session token. The ACPs-R runtime itself is the local trust boundary when it
  imports `CONNECTOR`.
- **Authorization:** deny-by-default RBAC by role/permission; every API method is
  classified. Unknown methods and three authentication-control methods are
  refused before any HTTP request. Sensitive read objects require administrator
  via `api.call`; curated tools keep minimised projections for viewers. Zabbix's
  own user/role/group permissions remain an independent second gate (ADR 0004).
- **Audit:** every outcome (`allow`/`deny`/`error`) appends to a SHA-256
  hash-chained JSONL ledger. Records store parameter/result digests only, never
  raw payloads or secrets. Verify with `zabbix-acps audit verify --file PATH`.

## Capabilities (32)

Governance, wiki and API discovery (9): `zabbix.acps.server.status`,
`whoami`, `policy.describe`, `audit.recent`, `audit.verify`, `api.methods`,
`api.call`, `wiki.search`, `wiki.read`.

Monitoring reads (19): `host.list`, `hostgroup.list`, `item.list`,
`history.get`, `trend.get`, `trigger.list`, `problem.list`, `event.list`,
`alert.list`, `template.list`, `maintenance.list`, `map.list`, `graph.list`,
`dashboard.list`, `proxy.list`, `service.list`, `sla.list`, `user.list`
(admin), `auditlog.list` (admin).

Actions (4): `event.acknowledge` (responder), `maintenance.create`,
`maintenance.update`, `maintenance.delete` (operator). Other writes go through
`api.call` under the same RBAC classification.

`api.methods` returns only methods allowed for the current role. `api.call`
accepts any of the 232 pinned Zabbix 8.0 methods (including `apiinfo.version`),
rejects unknown or blocked methods before any HTTP call and maps every method
to a permission atom. All inputs are validated against the JSON Schema in the
manifest.

## Run it

Requirements: Python 3.12+. The core and HTTP client use only the standard
library; install `pytest` only for tests.

```bash
cd zhangruiyi-felix-acps-connector-zabbix
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[test]"
```

Environment (or a 0600 env file your launcher reads):

| Variable | Required | Meaning |
|---|:---:|---|
| `ZABBIX_API_URL` | yes | `.../api_jsonrpc.php`; HTTPS required except loopback. An origin alone is normalized to `/api_jsonrpc.php`. |
| `ZABBIX_API_TOKEN` | one auth mode | Zabbix API token, sent as `Authorization: Bearer`. |
| `ZABBIX_USERNAME`, `ZABBIX_PASSWORD` | one auth mode | Alternative to token; `user.login` session is cached in memory. |
| `ZABBIX_ACPS_AUDIT_FILE` | no | Default `~/.local/state/zabbix-acps/audit.jsonl` (created 0600). |
| `ZABBIX_ACPS_LOCAL_ROLE` | no | `viewer` (default), `responder`, `operator`, `administrator`. |
| `ZABBIX_ACPS_AUTH_MODE` | no | `loopback` (default) or `bearer`. |
| `ZABBIX_ACPS_PRINCIPALS_JSON` / `_FILE` | bearer | List of `{name, role, token_sha256}`; generate a digest with `zabbix-acps token-hash`. A principals file must be 0600. |
| `ZABBIX_ACPS_TIMEOUT_SECONDS` | no | Request timeout, default 20. |
| `ZABBIX_TLS_VERIFY`, `ZABBIX_CA_BUNDLE` | no | TLS verification options. |

CLI smoke tests without a runtime:

```bash
.venv/bin/python -m zabbix_acps manifest
.venv/bin/python -m zabbix_acps call zabbix.acps.server.status
.venv/bin/python -m zabbix_acps call zabbix.acps.host.list '{"limit":5}'
.venv/bin/python -m zabbix_acps audit verify --file "$ZABBIX_ACPS_AUDIT_FILE"
```

### ACPs-R runtime integration

`acps-connector.json` is consumed by the ACPs-R native runtime through
`ACPS_CONNECTOR_SPECS`. The reference runtime hard-codes 15 pilot connector
ids; add the sixteenth id with the supplied patch:

```bash
cd <path-to-acps-refactored>
git apply <path-to-this-repo>/patches/acps-refactored-add-zabbix-connector.patch
PYTHONPATH=<this-repo>/src:<acps-refactored>/src \
ACPS_CONNECTOR_SPECS="$(pwd)/<this-repo>/acps-connector.json" \
ACPS_APP_KEY=local-dev-key ACPS_DATA_DIR=.acps-runtime \
  python -m acps_refactored.native_runtime
```

The patch only adds `zabbix.acps` to the id set; the runtime handles consent,
purpose/data-class policy and its own audit, while this connector adds its own
authentication, RBAC and audit chain around the provider call. See
[`docs/acps-r-runtime-integration.md`](docs/acps-r-runtime-integration.md).

## Wiki

Bundled documentation under `src/zabbix_acps/wiki/` has two spaces:

- **user** — getting started, incident triage, maintenance windows, host/item
  inventory, history/trends, API pass-through.
- **tech** — architecture, 4A/RBAC, API catalog, audit ledger, security/secrets,
  Kali Lab deployment.

Use the `zabbix.acps.wiki.search` and `zabbix.acps.wiki.read` capabilities.
Search returns a path that read accepts; traversal and non-`.md` paths are
refused.

## Verification and evidence

```bash
# unit + fixture suite (no live Zabbix required)
PYTHONPATH=src:<acps-refactored>/src .venv/bin/python -m pytest -o addopts= -q
```

- [`docs/evidence/green.txt`](docs/evidence/green.txt) — current green run.
- [`docs/evidence/red.txt`](docs/evidence/red.txt) — original TDD red run.
- [`docs/evidence/live/README.md`](docs/evidence/live/README.md) — live Zabbix
  8.0.1 evidence: reads, RBAC denial, event-ack roundtrip, maintenance write,
  audit verification and restart persistence probe.
- [`docs/evidence/v0.2.0-acps-only.md`](docs/evidence/v0.2.0-acps-only.md) —
  verification that MCP was fully removed (code, dependency, CLI, config).
- [`docs/evidence/fork-publication.md`](docs/evidence/fork-publication.md) —
  official zabbix/zabbix fork link, base/adaptation commits and comparison proof.
- [`docs/archive/mcp-bridge-v0.1.0/code-review.md`](docs/archive/mcp-bridge-v0.1.0/code-review.md) — v0.1.0
  two-axis review record (historical; its MCP findings were fixed before
  removal).
- [`docs/archive/mcp-bridge-v0.1.0/`](docs/archive/mcp-bridge-v0.1.0/README.md)
  — archived v0.1.0 MCP compatibility experiment; not active code.

The live target is the real Zabbix 8.0.1 deployed on the Kali Lab Kubernetes
stack: Web/API `http://127.0.0.1:8081` (namespace `zabbix`). Credentials live
only in a 0600 file outside this repository.

## Repository map

| Path | Purpose |
|---|---|
| `acps-connector.json` | Generated ACPs-R manifest (32 capabilities, v0.2.0). |
| `src/zabbix_acps/` | Settings, client, auth, RBAC, audit, validator, wiki, service, ACPs connector, CLI. |
| `src/zabbix_acps/data/api_methods_8.0.json` | Pinned 232-method Zabbix 8.0 catalog with provenance. |
| `src/zabbix_acps/wiki/{user,tech}/` | Bundled wiki pages. |
| `docs/spec.md`, `docs/tickets/`, `docs/adr/` | Specification, tickets, decisions (ADR 0005 removes MCP). |
| `docs/research.md`, `GLOSSARY.md` | Primary-source research and vocabulary (historical MCP research is marked superseded). |
| `docs/archive/mcp-bridge-v0.1.0/` | Historical MCP compatibility evidence only. |
| `patches/` | Explicit acps-refactored id allowlist patch. |
| `.agents/skills/`, `skills-lock.json` | Matt Pocock project skills, pinned. |
| `scripts/build_manifest.py`, `scripts/live_acceptance.py` | Manifest regeneration and live Zabbix acceptance. |
| `references/` | Local pinned source snapshots (gitignored; see research notes). |

## Boundaries

- Local hash-chained ledger detects edits, gaps, broken links and malformed
  records, not a full chain rewrite or tail truncation.
- Connector RBAC is role/capability-level; fine-grained per-host-group scoping
  is delegated to Zabbix's own permissions in v1.
- One Zabbix endpoint per connector instance.
- The API catalog is pinned to 8.0; new methods stay blocked until refreshed and
  reviewed. Zabbix 8.0.1 is the live-tested version.
- `api.call` is a raw pass-through for administrators, not a field-level DLP
  layer; curated tools provide minimised projections.
- No OAuth authorization server, multi-tenant router, admin portal, PDF report
  generator, MCP bridge or MCP dependency.
- The official Zabbix 8.0 repository ships its own MCP server. This fork
  deliberately uses ACPs instead; see `docs/research.md` for that finding.

## License and sources

The standalone connector repo is Apache-2.0. Upstream Zabbix is AGPL-3.0; the
fork preserves its licence and notices. Upstream reference projects are not
vendored. See [`NOTICE`](NOTICE) and [`docs/research.md`](docs/research.md) for
source pins.
