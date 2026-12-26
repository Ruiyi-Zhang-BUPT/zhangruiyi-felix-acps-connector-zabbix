# Repository guidance

Read `GLOSSARY.md`, `docs/spec.md` and `docs/adr/` before changing behaviour.

- The project skills installed under `.agents/skills/` come from the User-invoked section of mattpocock/skills at the commit in `skills-lock.json`. `grill-with-docs` is the planning flow, `implement-spec` / `implement` the implementation flow, and `triage` handles bug tickets.
- Keep `acps-connector.json` generated from `src/zabbix_acps/catalog.py`; run `python scripts/build_manifest.py`.
- Contract: every capability declared in code must match the manifest exactly; `CONNECTOR.capabilities()` must deep-equal it.
- Never put credentials in payloads, docs, logs, audit entries, fixtures or git. Tests use synthetic values only.
- `ZABBIX_ACPS_AUDIT_FILE` is append-only. Do not rewrite it for tests outside tmp paths.
- The normal verification command is `python -m pytest -q`. Use Python 3.12+.
- The MCP bridge must not add authorization or post-processing rules of its own: put policy in `ZabbixService`.
