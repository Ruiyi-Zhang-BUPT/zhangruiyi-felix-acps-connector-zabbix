# MCP bridge for DeepSeek Harness

Run the bridge over Streamable HTTP:

```
zabbix-acps serve --transport streamable-http --host 127.0.0.1 --port 8765
```

The endpoint is `http://127.0.0.1:8765/mcp`. In DSH open Plugins → Connectors
→ Add MCP server, choose URL, enter the endpoint and save. The server name
becomes an `mcp-server-<name>` row in the profile patch. DSH's MCP manager
probes and lists the tools.

Each MCP tool name is the capability id with dots replaced by underscores:
`zabbix_acps_host_list`, `zabbix_acps_problem_list`, `zabbix_acps_whoami`, and
so on. Input schemas in `tools/list` are the same JSON Schemas as in
`acps-connector.json`. The bridge supports stdio too; stdio callers use the
local principal of the process environment. It does not implement its own
policy: a bearer token, when present, is authenticated in the core.

Only loopback HTTP binding is allowed in loopback mode. Binding a non-loopback
host requires `ZABBIX_ACPS_AUTH_MODE=bearer` and a principals file; otherwise
startup exits with an error. For DSH acceptance, use loopback and set a local
role explicitly, for example `ZABBIX_ACPS_LOCAL_ROLE=administrator`, in the
server's environment. Keep that env file 0600 and outside git.
