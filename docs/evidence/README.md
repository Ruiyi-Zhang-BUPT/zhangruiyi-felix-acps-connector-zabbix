# Evidence index

| Evidence | What it shows |
|---|---|
| `red.txt` | Tests were written before the implementation; the first run failed at `ModuleNotFoundError: zabbix_acps.settings`. |
| `green.txt` | Fixture/unit/MCP integration suite after implementation. Run command and pass count are recorded at the top. This does not count live acceptance. |
| `code-review.md` | Fresh-context two-axis review (Spec and Standards), findings and disposition. |
| `live/` | Live Zabbix 8.0.1 evidence (server status, reads, RBAC denial, maintenance write, audit verification, DSH Connectors test), kept separate from fixture results. |

The live test env file and Zabbix credential file are outside the repository and
never included here. Live JSON contains only counts, ids, versions, status and
digests.
