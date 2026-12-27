# Security and secret handling

Secrets are read only from the process environment (or a 0600 env file that
your launcher sources). They are never accepted as capability payloads and
never returned in tool output. `Settings` stores token/password fields with
`repr=False`; the Zabbix client redacts all configured secrets from error
messages.

URL policy: HTTPS is required except for loopback lab endpoints. URLs with
embedded credentials, query strings or fragments are refused. The HTTP opener
does not follow redirects, so a Bearer credential is not replayed elsewhere.
Every response is bounded (default 4,000,000 bytes); JSON-RPC response ids must
match the request id.

Inbound: loopback mode accepts local calls only and rejects other peer
addresses. Bearer mode hashes incoming tokens with SHA-256 and uses
constant-time comparison. There is no default bearer token. A principals file
must be mode 0600. The connector has no HTTP listener in v0.2.0: ACPs-R is the
in-process runtime boundary; MCP was removed (ADR 0005).

Example env file (placeholder values):

```
ZABBIX_API_URL=http://127.0.0.1:8081/api_jsonrpc.php
ZABBIX_API_TOKEN=replace-me
ZABBIX_ACPS_AUTH_MODE=loopback
ZABBIX_ACPS_LOCAL_ROLE=viewer
```
