# Zabbix ACPs Connector Glossary

This glossary fixes the vocabulary for this repository. It states meanings, not implementation details.

| Term | Meaning |
|---|---|
| **Zabbix ACPs connector** | The independent capability provider in this repository. It turns Zabbix's JSON-RPC API into governed agent-facing capabilities. Its connector id is `zabbix.acps`. |
| **Capability** | One named, schema-defined operation exposed through the ACPs-R connector contract. A capability has an id prefixed with `zabbix.acps.`, an input schema, a data class, allowed purposes, and a retention period. |
| **Curated capability** | A task-oriented capability with a narrow input schema, for example `zabbix.acps.problem.list`. It is the preferred path for agents. |
| **API pass-through** | `zabbix.acps.api.call`: calls a named Zabbix JSON-RPC method from the pinned API method catalog. It is still authorization-checked and audit-recorded. |
| **API method catalog** | The 232 Zabbix 8.0 API methods extracted from the official 8.0 method reference and pinned to upstream commit `5e24c5c12442a29eeedc7e09259284b983e87a5b`. |
| **ACPs-R manifest** | `acps-connector.json`, using schema `acps-r-connector/v0.2` and api version `acps-r-connector-api/v0.2`: connector id, version, entrypoint, provider AIC and capability declarations. |
| **Native ACPs surface** | The in-process `CONNECTOR` object (`capabilities()` and `invoke(capability_id, payload)`), imported by an ACPs-R runtime. |
| **MCP bridge** | The compatibility surface in `zabbix_acps.mcp_server`. It exposes the same governed capabilities as MCP tools over stdio or Streamable HTTP so DSH's Connectors page can connect to the connector. It is not a second policy engine. |
| **4A** | The four governance concerns this connector covers itself and maps onto Zabbix: **Account**, **Authentication**, **Authorization**, **Audit**. |
| **Account** | A connector principal with a stable name, a role and (for bearer mode) a token digest. Account credentials are never stored in capability payloads or outputs. |
| **Authentication** | Determining who is calling. Inbound: loopback-local principal (bound to loopback only) or Bearer token matched against a principal token digest. Outbound: Zabbix API token or a `user.login` session held only by the connector process. |
| **Authorization** | Deciding whether an authenticated principal may perform a capability. Implemented as deny-by-default RBAC. Zabbix's own user, role and host-group permissions remain an independent second gate. |
| **RBAC** | Role-Based Access Control. The connector roles are `viewer`, `responder`, `operator`, `administrator`, each a finite set of permissions. |
| **Permission** | A named authorization atom such as `monitor.read`, `incident.respond`, `monitor.write`, `admin.read`, `admin.write`, `audit.read`, `wiki.read`, `status.read`, `policy.read`, `api.read`. |
| **Audit chain** | Append-only JSONL in which each record includes the SHA-256 hash of the previous record and its own digest. It records decisions and metadata, never raw credentials or full parameter payloads. Verification detects edits, gaps and broken links. |
| **Purpose** | The ACPs-R declared reason for a capability call. Every capability declares at least one allowed purpose. |
| **Data class** | ACPs-R classification: `public`, `internal`, `sensitive_personal`, `important_core`. Each capability declares its maximum. |
| **Technical wiki** | Builder-facing documentation bundled in the connector and searchable through `zabbix.acps.wiki.search` / `zabbix.acps.wiki.read` (space `tech`). |
| **User wiki** | Agent/user-facing playbooks and task recipes bundled in the connector (space `user`). |
| **Kali Lab** | The local Docker Desktop Kubernetes lab and native control panel in `docker-k8s-lab/`. The real Zabbix test instance for this connector is deployed there. |
