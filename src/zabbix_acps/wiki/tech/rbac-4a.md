# 4A and RBAC model

4A here means Account, Authentication, Authorization and Audit.

- Account: `zabbix_acps.settings.PrincipalCredential` stores a name, role and
  SHA-256 token digest. Zabbix accounts are managed through the Zabbix API
  (administrator role) and remain governed by Zabbix user roles/groups.
- Authentication: inbound callers use loopback identity (HTTP on 127.0.0.1,
  stdio or in-process ACPs) or a Bearer token matched with
  `hmac.compare_digest` against stored digests. Outbound authentication uses a
  Zabbix API token or a cached `user.login` session token. Passwords are never
  logged.
- Authorization: RBAC is deny-by-default. Roles are `viewer`, `responder`,
  `operator`, `administrator`. Viewer gets monitoring reads; responder adds
  `incident.respond` (event.acknowledge); operator adds `monitor.write` for an
  explicit allowlist of monitoring configuration objects (hosts, items,
  triggers, templates, maintenance, dashboards and similar). Writes to actions,
  media types, scripts, global macros, proxies, discovery, HTTP tests or
  history clearing require administrator (`admin.write`). Administrator also
  gets `admin.read` and `audit.read`; sensitive read objects such as alert,
  usermacro, mediatype, proxy and httptest are administrator-only in the raw
  `api.call` even though their curated minimised tools stay available to
  viewers.
- Audit: every invocation outcome (allow, deny, error) appends a record to a
  hash-chained JSONL ledger. Records contain metadata and digests, never raw
  payloads or secrets.

Connector RBAC can only narrow the outbound Zabbix identity's permissions; it
cannot increase them. The active surface is in-process through the ACPs-R
runtime; there is no MCP listener in v0.2.0.
