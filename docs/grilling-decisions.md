# Planning decisions (grill-with-docs round, 2026-12-27)

The user provided the destination and explicit priority ("truly reforming ... with everything zabbix server has, 4A, RBAC, API, tech wiki, user wiki", then "test it successfully on dsh's connector" and the Kali Lab K8s deployment/all-services update). The following decisions were self-grilled against primary sources and accepted before implementation.

| # | Decision | Recommended answer used | Why |
|---|---|---|---|
| 1 | What is the primary deliverable? | Independent repo `zhangruiyi-felix-acps-connector-zabbix`, connector id `zabbix.acps` | Fits the 15-connector naming series and can be published under Ruiyi-Zhang-BUPT. |
| 2 | ACPs-R or plain MCP? | Both: native ACPs object + manifest first; a thin MCP Streamable HTTP bridge for DSH | The user asked for an "ACPs connector" and explicitly asked for a DSH connector test. |
| 3 | Fixed connector allowlist? | Do not hijack an existing id; include a registry patch for acps-refactored | Truthful naming; avoids conflicts with the 15 deployed connectors. |
| 4 | Scope of API coverage? | All 232 current Zabbix 8.0 API methods through one validated pass-through plus curated task tools | "Everything zabbix server has" without 232 tools polluting context. |
| 5 | 4A model? | Account registry, inbound bearer + outbound token/session auth, RBAC, hash-chained audit | Covers all four A's in the connector and respects Zabbix's own RBAC as final authority. |
| 6 | Role set? | viewer, responder, operator, administrator | Small, understandable, deny-by-default; matches monitoring operations. |
| 7 | Wiki? | Bundled markdown, split user + tech, searchable via 2 capabilities | Makes docs part of the connector surface and testable. |
| 8 | Secrets? | Env/config file, 0600 outside git; never in payload/output/audit | Required for safe DSH use. |
| 9 | Deployment? | Real Zabbix 8.0 on Kali Lab K8s (new namespace `zabbix`) | User's updated instruction; also serves as live integration target. |
| 10 | All-services controls? | Global Start all / Stop all over all panel-managed stacks; preserve PVCs; exclude infrastructure and unmanaged DeerFlow/HexStrike | User asked Kali Lab to build this ability; design recorded in the Kali Lab project. |
| 11 | Verification? | Unit tests + harness fixture + live Zabbix 8.0 + DSH Connectors page real test | Prevents fixture-only claims. |
| 12 | Non-goals? | High-availability Zabbix, TLS-in-K8s, reverse proxy SSO, fine-grained per-host connector scopes in v1 | Kept honest as boundaries. |

## Facts checked before deciding

- Official Zabbix 8.0 docs list 232 API methods (links extracted from the 8.0 method reference on 2026-12-27).
- Zabbix 8.0's docker repository now includes an official `zabbix-mcp-server` image: per-request Zabbix API token, tool allow/deny env rules, problem/maintenance write tools enabled by default. This updates the user's earlier premise; it does not remove the need for this independent ACPs/4A connector.
- The acps-refactored v0.2 loader accepts only 15 fixed connector ids and compares `capabilities()` with the manifest.
- DSH Connectors is an MCP manager UI. It lists profile MCP server rows and supports Streamable HTTP servers with URL/bearer/headers.


## v0.2.0 addendum (2026-12-27, turn 2)

The user clarified the direction: the fully ACPs-adapted Zabbix project should not
use MCP because MCP has protocol/dependency drawbacks. Decision #2 (dual surface)
is therefore superseded: the MCP bridge, dependency, CLI serve command, tests,
wiki page and DSH connector row were removed; ACPs is the only surface (ADR 0005).
The user also asked to upload the Zabbix source and make its origin clear: an
actual GitHub fork of `zabbix/zabbix` now carries the ACPs adaptation under
`acps/` with `ACPS_FORK.md` provenance.
