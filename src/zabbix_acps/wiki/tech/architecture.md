# Architecture: one governed core, one ACPs-native surface

The connector is a Python package with a single governed core,
`zabbix_acps.service.ZabbixService`. The core owns payload validation,
authentication, RBAC, audit and Zabbix HTTP access.

There is exactly one integration surface:

- The ACPs-native entrypoint `zabbix_acps.connector:CONNECTOR` with
  `capabilities()` and `invoke(capability_id, payload)`, plus
  `acps-connector.json` generated from `zabbix_acps.catalog`.
- The ACPs-R runtime loads the manifest through `ACPS_CONNECTOR_SPECS` and
  routes calls into `CONNECTOR`. The id allowlist extension is supplied as a
  patch in `patches/`.

There is no MCP or A2A bridge in v0.2.0 (ADR 0005) and no network listener in
the connector. The runtime owns consent, purpose and data-class enforcement;
this connector contributes its own authentication, RBAC and hash-chained audit
around the provider call. The core never uses an LLM and has no network side
effects outside the configured Zabbix endpoint.

Modules: `settings` (env), `client` (JSON-RPC), `auth` (principal), `rbac`
(role permissions and API classification), `audit` (hash chain), `validate`
(schema subset), `wiki`, `service` (dispatch), `catalog`, `connector`, `cli`.
