# 03: 4A: principals, RBAC, and hash-chained audit

**Status:** done

**What to build:** principal registry, token digest verification, permission/role matrix, loopback binding guard, audit append/verify.

**Blocked by:** 01

## Acceptance criteria

- [x] loopback + default role viewer works; bearer mode validates token digests; wrong token denied.
- [x] viewer denied event acknowledgement; responder allowed; operator allowed maintenance write; viewer denied; admin-only reads denied below administrator.
- [x] every allow/deny outcome writes a chained audit record; no raw payload/password/token recorded.
- [x] tampering with a record or breaking prev_hash makes verify fail with first_bad_seq.
- [x] audit files are 0600 and concurrent appends remain a single valid chain.
