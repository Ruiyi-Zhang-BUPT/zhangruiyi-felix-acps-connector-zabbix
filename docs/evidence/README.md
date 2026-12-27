# Evidence index (v0.2.0, ACPs-only)

| Evidence | What it shows |
|---|---|
| `red.txt` | Original TDD red run (tests before implementation). |
| `green.txt` | Current green run (fixture/unit tests, no live Zabbix). |
| `v0.2.0-acps-only.md` | Verification that MCP code, dependency, CLI command, listener and DSH row were removed. |
| `fork-publication.md` | Official zabbix/zabbix fork parent, base/adaptation commits and diff proof. |
| `live/` | Live Zabbix 8.0.1 evidence: reads, RBAC denial, event acknowledge roundtrip, maintenance write, audit verification, persistence probe. |
| `../archive/mcp-bridge-v0.1.0/` | Historical v0.1.0 MCP bridge experiment, code review and DSH evidence. NOT active. |

The live test env file and Zabbix credential file are outside the repository
and never included here. Live JSON contains only counts, ids, versions, status
and digests.
