# Audit ledger and verification

Default path: `~/.local/state/zabbix-acps/audit.jsonl` (override with
`ZABBIX_ACPS_AUDIT_FILE`). The file is created 0600. Each line is one JSON
object with: seq, ts, principal, role, capability, permission, decision
(allow/deny/error), reason, params_digest, result_digest, duration_ms, trace_id,
prev_hash and hash.

`hash` is SHA-256 over the canonical JSON of the record without `hash`;
`prev_hash` is the previous record's hash, or 64 zeros for record 1. The ledger
records only digests of the payload/result, never raw values. `audit.verify`
checks sequence continuity, predecessor links and record digests and returns
`ok`, `count`, `first_bad_seq`, `error`.

Boundaries: this is local tamper-evidence, not an immutable remote store. An
attacker with full file-rewrite access could recompute the whole chain, and
tail truncation is not detectable from the local file alone. Ship
copies to an append-only store for stronger guarantees.

Verification from a shell: `zabbix-acps audit verify --file PATH`.
