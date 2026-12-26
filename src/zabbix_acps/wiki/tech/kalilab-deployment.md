# Kali Lab deployment and acceptance

The live acceptance target is the Zabbix service on the Kali Lab local
Kubernetes stack (Docker Desktop, namespace `zabbix`). PostgreSQL, Zabbix
server and Zabbix web are managed as one stack by the Kali Lab control panel.
The panel's Start/Stop controls scale the stack down to zero Pods while keeping
the database PVC, Services, ConfigMaps and Secret; starting restores it in
dependency order.

The connector talks to the web/API LoadBalancer endpoint on the host. The API
URL must end in `/api_jsonrpc.php`. After a restart, verify the API version,
log in with the configured identity and call `host.list` before running larger
commands. Use the panel's global Start all services / Stop all services only
when you intend to affect every managed lab stack.

Acceptance evidence is kept under `docs/evidence/live/`: API version and login
checks, read/write calls, RBAC denials, audit verification, and the DSH
Connectors screenshot. Credentials belong in a separate 0600 env file and must
never be committed.
