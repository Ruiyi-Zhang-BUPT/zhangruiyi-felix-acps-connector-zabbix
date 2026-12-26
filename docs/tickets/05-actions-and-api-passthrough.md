# 05: Incident response, maintenance, and full API pass-through

**Status:** done

**What to build:** event.acknowledge, maintenance.create/update/delete; `api.methods` and `api.call` over the 232-method pinned 8.0 catalog with permission classification and blocked auth methods.

**Blocked by:** 02, 03

## Acceptance criteria

- [x] event.acknowledge builds correct action bitmask and requires incident.respond.
- [x] maintenance lifecycle works via typed inputs; requires monitor.write.
- [x] api.methods filters to the caller's currently allowed methods.
- [x] api.call rejects unknown methods, `user.login`/`user.logout`/`user.checkauthentication`, malformed params, and role-denied methods before any HTTP.
- [x] admin-only objects/settings require administrator; normal reads viewer; normal writes operator.
