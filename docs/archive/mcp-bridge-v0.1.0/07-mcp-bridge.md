> **Archived v0.1.0** — MCP compatibility bridge removed in v0.2.0. Content is historical.

# 07: MCP compatibility bridge (stdio + Streamable HTTP)

**Status:** superseded (v0.2.0 removed the MCP bridge)

**What to build:** MCP server exposing the governed capabilities as tools with sanitized names; run over stdio and Streamable HTTP for DSH; bearer or loopback auth context; no policy bypass.

**Blocked by:** 04, 05, 06

## Acceptance criteria

- [x] `tools/list` returns 32 tools with manifest schemas.
- [x] a real MCP client can initialize and call `zabbix_acps_whoami`, `..._server_status`, `..._host_list`.
- [x] MCP call on behalf of a viewer cannot bypass RBAC.
- [x] non-loopback HTTP refuses to start without bearer mode; loopback binds default.
- [x] server lifecycle documented (start script, env file, log path, port).
