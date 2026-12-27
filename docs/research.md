> **Historical note (v0.2.0):** this research was collected for the v0.1.0 connector. The optional MCP compatibility bridge mentioned below was removed in v0.2.0 (ADR 0005); MCP research findings remain for context only. The active connector is ACPs-native only.

# Research notes, 2026-12-27

All sources below were read from the named upstreams, not from memory.

## Upstream pins

| Source | Pin | What it gave us |
|---|---|---|
| `zabbix/zabbix` | `master` @ `5e24c5c12442a29eeedc7e09259284b983e87a5b` | 77 API service classes, `API.php`, `CApiService`, `CApiServiceFactory`, `CApiWrapper`, `CAPIInfo`. The directory snapshot is in `references/zabbix-api/` with the commit in `COMMIT_SHA`. |
| `zabbix/zabbix-docker` | branch `8.0` @ `c051ae89b13512b4cafb700293e5e68a3e634b17` | Official 8.0 compose, image names/tags, `kubernetes.yaml` example, `Dockerfiles/mcp-server/README.md`, `examples/mcp/compose.yaml`. Snapshot in `references/zabbix-docker/`. |
| Zabbix 8.0 manual | <https://www.zabbix.com/documentation/current/en/manual/api/reference> | Authoritative method list: **232 methods** including `apiinfo.version` (after removing object pages, `*/object`). Saved as `references/zabbix-docs/api-methods-8.0.json` and the raw page as `api-reference.html`. |
| `AIP-PUB/ACPs-community` | local clone `a0bb0b5` | ACPs v2.x protocol family: AIC/ATR/ADP/AIP/AMP/AAC. AAC defines authorization, RBAC input, and audit requirements; it does not prescribe one connector implementation. |
| `acps-refactored` contract | local full source | `acps-connector.json` shape, capability required/forbidden fields, connector-id prefix rule, `capabilities()` == manifest check, and the fixed 15 pilot connector ids. |
| Five MCP references | cloned under `references/zabbix-mcp-references/`; missing two READMEs fetched by GitHub API | Feature comparison and failure modes; see next section. |
| `mattpocock/skills` | commit `688f28b1fffc493a91d0d92f4a41ec1a8a853194` | The User-invoked workflow skills installed under `.agents/skills`, with supporting `grilling`, `domain-modeling`, `tdd`, `code-review`. |

Transport note: direct `git clone https://github.com/zabbix/...` repeatedly failed with `RPC failed; curl 28/56` on this network. The pinned Zabbix API files were fetched through the GitHub Contents API and zabbix-docker through codeload at the branch's pinned commit. Do not treat the snapshot directories as full checkouts. `zabbix-docker/` is a pinned working tree without history.

## What the reference MCP implementations teach us

| Project | Shape | Strengths | Gap for this goal |
|---|---|---|---|
| `initMAX/zabbix-mcp-server` | Python service, 256 MCP tools, Zabbix 5.0–8.0, multi-server | Broadest tool surface; admin portal, OAuth 2.1, bearer auth, PDF reports; AGPL-3.0. | Heavy context footprint, operational complexity, not ACPs-R, no connector-level RBAC/audit chain. |
| `mpeirone/zabbix-mcp-server` | 3 generic tools (`zabbix_api`, docs, list) | Entire API through a small context; docs lookup; read-only mode; workflow allow/deny filtering. | Generic call is the only path (less guidance); no 4A ledger or wiki surface. |
| `mhajder/zabbix-mcp` | FastMCP, PyPI, about 50 tools | Write tools for maintenance and event acknowledgement; selected read-only mode; tag filtering; rate limits. | Not ACPs-R; unclear static RBAC; token lives in env of one server identity. |
| `WYRE-AI/zabbix-mcp` | TypeScript read-only MCP | Excellent least-privilege default: only allowlisted `*.get`; no generic JSON-RPC passthrough; safe field redaction. | Read-only by design; no write/incident response, no 4A/wiki. |
| `HexaMCP/ZabbixMCP` | FastMCP client/server + SSL/WHOIS checks | Docs- and domain-monitoring flavour. | Narrow; custom MCP client; not suitable as a general Zabbix control plane. |

## Important finding: Zabbix 8.0 now ships an official MCP server

The pinned `zabbix/zabbix-docker` 8.0 tree contains `Dockerfiles/mcp-server/README.md` and `examples/mcp/compose.yaml`. The official image is `zabbix/zabbix-mcp-server` (tags such as `alpine-8.0-latest`). Key properties from that README:

- The server keeps no credentials of its own: **every request carries the caller's Zabbix API token in `Authorization: Bearer`**, so Zabbix's own permissions and audit apply.
- It exposes Streamable HTTP at `/mcp`.
- It has indexed allow/deny tool rules (`ZBX_ALLOWTOOL_*`, `ZBX_DENYTOOL_*`, regex rules), default denies for `item_get`, `lld_get`, `interface_get`, `macro_get`, `history_get`, and write tools for `problem_*` and `maintenance_*` enabled by default.
- It is **not** an ACPs-R connector and has no connector-side 4A ledger, static role/permission matrix or bundled two-space wiki.

So the user's premise "MCP for Zabbix is not officially supported" was true when the prompt was written, but the pinned 8.0 tree now has an official component. We should tell the user this in the final report: the official component is a useful minimal-token pass-through; this project's differentiators are ACPs-native discovery/governance, 4A, RBAC, hash-chained audit, full API catalog + curated tasks and searchable user/tech wiki.

## Zabbix API facts

- API endpoint: POST JSON-RPC 2.0 to `/api_jsonrpc.php`, `Content-Type: application/json-rpc`.
- Since 5.4 the `auth` request property is replaced by an `Authorization: Bearer <token>` header. Both API tokens and session tokens from `user.login` use that header in this connector.
- `apiinfo.version` is unauthenticated and is the connection probe.
- The 8.0 manual reference page names 232 callable methods, including `apiinfo.version` (API info page). Service class names map to objects via `CApiServiceFactory::API_SERVICES` (e.g. `CHost` → `host`). We use the manual list, not a regex over service classes, because service classes also contain internal public methods such as `updateForce` and `validateDeleteForce`.
- Write methods of note: `event.acknowledge` (action bitmask 1 close, 2 acknowledge, 4 add message, 8 change severity, 16 unacknowledge, 32 suppress, 64 unsuppress), `maintenance.create/update/delete` (timeperiods + groupids/hostids), `problem.*` only has get in 8.0; incidents are manipulated with events.
- Zabbix has no built-in API rate limit. A connector must provide its own timeouts and size limits.

## DSH connector facts (running 0.3.0-rc.5 Desktop)

- Connectors tab is the experimental `@deepseek-ai/dsh-client-ui-connectors` bundle (enabled in this profile).
- **Add MCP server** writes a `@deepseek-ai/dsh-mcp-manager/server` row to the profile patch, e.g. `mcp-server-<name>` with serverName, transport `streamable-http`, url and optional headers. Saving a new server keeps it switched on.
- `streamable-http` is supported directly. A URL-only server can use no authentication; bearer tokens and headers are stored in the credential service as `${credential:...}` references, not in the row.
- The manager lists row status, supports probe (`Test connection`) and live reload. See `@deepseek-ai/dsh-mcp-manager/README.md` in the running install.

## ACPs-R connector contract facts

Required manifest fields exactly: `schema`, `api_version`, `connector_id`, `version`, `entrypoint`, `provider_aic`, `capabilities`. Each capability exactly: `id`, `title`, `description`, `input_schema`, `allowed_purposes`, `max_data_class`, `allow_raw_sensitive`, `retention_days`. Capability ids must start with `<connector_id>.`; capabilities() must equal the manifest. `CONNECTOR_IDS` in `acps_refactored/native_runtime/connector_contract.py` is a fixed 15-pilot allowlist. This project therefore treats `zabbix.acps` as a new connector id and ships an explicit registry patch rather than editing the shared runtime behind its back.

## ACPs-community components (all reviewed for fit)

`acps-specs` (10 protocol documents), `acps-sdk` (Python), `acps-cli`, `acps-docs`, `acps-infra`, `ca-server`, `registry-server`, `discovery-server`, `mq-auth-server`, `monitor-server`, `demo-leader`, `demo-partner`, `contrib/acps-sdk-node`. The AAC specification (10-ACPs-spec-AAC) says authorization may use RBAC and every decision should produce audit evidence that does not leak tokens. That is the model adopted here; no ACPs community component provides a ready-made "connector SDK", so the ACPs-R connector contract is the closest contract.
