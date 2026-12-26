# 02: Zabbix HTTP client and outbound authentication

**Status:** done

**What to build:** `ZabbixClient` JSON-RPC over urllib, API token and login-session modes, TLS/URL safety, timeouts, response caps, API error mapping.

**Blocked by:** 01

## Acceptance criteria

- [x] `apiinfo.version` succeeds without sending auth.
- [x] API token mode sends Authorization Bearer and no `auth` field.
- [x] username/password mode calls `user.login` once and caches the session; no password in logs/errors.
- [x] HTTP <= loopback allowed, non-loopback requires HTTPS; redirects refused; 4 MB cap.
- [x] Zabbix error codes become `ZabbixAPIError` with method, code, sanitized message.
