# Architecture: one governed core, two surfaces

The connector is a Python package with a single governed core,
`zabbix_acps.service.ZabbixService`. The core owns payload validation,
authentication, RBAC, audit and Zabbix HTTP access.

There are two thin surfaces:

1. The ACPs-native entrypoint `zabbix_acps.connector:CONNECTOR` with
   `capabilities()` and `invoke(capability_id, payload)`, plus
   `acps-connector.json` generated from `zabbix_acps.catalog`.
2. The MCP bridge `zabbix_acps.mcp_server`, exposing the same 32 capabilities
   over stdio or Streamable HTTP for DeepSeek Harness.

The MCP bridge cannot bypass authorization. It builds the same call context
(loopback, stdio, or bearer principal), passes arguments unchanged to the core,
and serialises the result. The core never uses an LLM and has no network side
effects outside the configured Zabbix endpoint.

Modules: `settings` (env), `client` (JSON-RPC), `auth` (principal), `rbac`
(role permissions and API classification), `audit` (hash chain), `validate`
(schema subset), `wiki`, `service` (dispatch), `catalog`, `connector`,
`mcp_server`, `cli`.
