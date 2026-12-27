# ACPs-R runtime integration

The manifest in this repository follows the `acps-r-connector/v0.2` contract and
the connector object exposes `capabilities()` and `invoke(capability_id, payload)`.
The object is `zabbix_acps.connector:CONNECTOR`.

The shared `acps-refactored` runtime in the earlier ACPs programme has a fixed
allowlist, `CONNECTOR_IDS`, containing only the 15 pilot connector ids. A new
connector id is refused by that loader (`connector_id 'zabbix.acps' is not in the
fixed 15 connector mapping`). This repository does not silently impersonate a
pilot connector id to get around the allowlist. Add the id explicitly:

```bash
cd <path-to-acps-refactored>
git apply <path-to-this-repo>/patches/acps-refactored-add-zabbix-connector.patch
PYTHONPATH=<this-repo>/src:<acps-refactored>/src \
ACPS_CONNECTOR_SPECS="$(pwd)/<this-repo>/acps-connector.json" \
ACPS_APP_KEY=local-dev-key ACPS_DATA_DIR=.acps-runtime \
  python -m acps_refactored.native_runtime
```

The patch only adds `"zabbix.acps"` to the id set (and updates the comment). It
does not change runtime policy, audit, consent, or masking. The test
`tests/test_manifest_contract.py::test_acps_ref_loader_accepts_manifest_after_registry_extension`
performs the same extension in memory and verifies that the full manifest
loads, its capability count is 32, and `capabilities()` equals the manifest.

Important boundary: the ACPs-R runtime governs consent/purpose/data-class
decisions in its own process. This connector adds its own inbound principal
authentication, RBAC and audit chain around the provider call. Both gates apply
when the connector is loaded by ACPs-R. The MCP bridge for DSH does not add a
second policy engine and always calls the same core.


v0.2.0 note: the ACPs-R runtime path is the only integration surface; the earlier MCP bridge and DSH connector row were removed (ADR 0005).
