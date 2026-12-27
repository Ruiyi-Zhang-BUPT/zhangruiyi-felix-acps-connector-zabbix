# Repository guidance

Read `GLOSSARY.md`, `docs/spec.md` and `docs/adr/` before changing behaviour.

- This is an **ACPs-native only** connector (v0.2.0). Do not add MCP, MCP SDKs,
  MCP servers/listeners or DSH Connectors integration; ADR 0005 removed them.
- The project skills installed under `.agents/skills/` come from the
  User-invoked section of mattpocock/skills at the commit in `skills-lock.json`.
- Keep `acps-connector.json` generated from `src/zabbix_acps/catalog.py`; run
  `python scripts/build_manifest.py`.
- Contract: every capability declared in code must match the manifest exactly;
  `CONNECTOR.capabilities()` must deep-equal it.
- Never put credentials in payloads, docs, logs, audit entries, fixtures or git.
  Tests use synthetic values only.
- `ZABBIX_ACPS_AUDIT_FILE` is append-only. Do not rewrite it for tests outside
  tmp paths.
- The normal verification command is `python -m pytest -q` (Python 3.12+).
- Source-origin rules: this project is adapted from official `zabbix/zabbix`
  (AGPL-3.0); the fork at `Ruiyi-Zhang-BUPT/zabbix` records that provenance in
  `ACPS_FORK.md`. Keep upstream notices intact.
