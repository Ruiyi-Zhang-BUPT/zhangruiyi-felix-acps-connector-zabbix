# 01: Manifest, capability catalog, and connector contract

**Status:** done

**What to build:** declare the v1 capability set, generate `acps-connector.json`, export `CONNECTOR.capabilities()` and `invoke()`, and validate the manifest shape.

**Blocked by:** none

## Acceptance criteria

- [x] Manifest has exactly the ACPs-R v0.2 connector fields and 32 capabilities.
- [x] `connector_id == "zabbix.acps"`, capability ids have the right prefix, versions/purposes/data classes valid.
- [x] `CONNECTOR.capabilities()` deep-equals manifest capabilities.
- [x] `CONNECTOR.invoke` rejects unknown capability ids and non-object payloads as ConnectorInputError.
- [x] `patches/acps-refactored-add-zabbix-connector.patch` and integration note exist.
