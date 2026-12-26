from __future__ import annotations

import copy
import importlib
import json
from pathlib import Path

import pytest

from zabbix_acps.catalog import build_manifest
from zabbix_acps.connector import CONNECTOR
from zabbix_acps.errors import ConnectorInputError

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "acps-connector.json"

ALLOWED_MANIFEST_FIELDS = {
    "schema",
    "api_version",
    "connector_id",
    "version",
    "entrypoint",
    "provider_aic",
    "capabilities",
}
ALLOWED_CAPABILITY_FIELDS = {
    "id",
    "title",
    "description",
    "input_schema",
    "allowed_purposes",
    "max_data_class",
    "allow_raw_sensitive",
    "retention_days",
}


def test_manifest_matches_generated_document():
    manifest = json.loads(MANIFEST_PATH.read_text())
    assert manifest == build_manifest()


def test_manifest_top_level_contract():
    manifest = json.loads(MANIFEST_PATH.read_text())
    assert set(manifest) == ALLOWED_MANIFEST_FIELDS
    assert manifest["schema"] == "acps-r-connector/v0.2"
    assert manifest["api_version"] == "acps-r-connector-api/v0.2"
    assert manifest["connector_id"] == "zabbix.acps"
    assert manifest["version"] == "0.1.0"
    assert manifest["entrypoint"] == "zabbix_acps.connector:CONNECTOR"


def test_capability_set_is_complete_and_well_formed():
    manifest = json.loads(MANIFEST_PATH.read_text())
    caps = manifest["capabilities"]
    assert len(caps) == 32
    ids = [cap["id"] for cap in caps]
    assert len(ids) == len(set(ids))
    for cap in caps:
        assert set(cap) == ALLOWED_CAPABILITY_FIELDS
        assert cap["id"].startswith("zabbix.acps.")
        assert cap["input_schema"]["type"] == "object"
        assert cap["allowed_purposes"] and len(set(cap["allowed_purposes"])) == len(cap["allowed_purposes"])
        assert cap["max_data_class"] in {"public", "internal", "sensitive_personal", "important_core"}
        assert isinstance(cap["allow_raw_sensitive"], bool)
        assert type(cap["retention_days"]) is int and cap["retention_days"] > 0
    expected = {suffix for suffix in (
        "server.status", "whoami", "policy.describe", "audit.recent", "audit.verify",
        "api.methods", "api.call", "wiki.search", "wiki.read", "host.list",
        "hostgroup.list", "item.list", "history.get", "trend.get", "trigger.list",
        "problem.list", "event.list", "alert.list", "template.list", "maintenance.list",
        "map.list", "graph.list", "dashboard.list", "proxy.list", "service.list",
        "sla.list", "user.list", "auditlog.list", "event.acknowledge", "maintenance.create",
        "maintenance.update", "maintenance.delete",
    )}
    assert {i.removeprefix("zabbix.acps.") for i in ids} == expected


def test_capabilities_returns_deep_copy_and_matches_manifest():
    manifest = json.loads(MANIFEST_PATH.read_text())
    caps = CONNECTOR.capabilities()
    assert caps == manifest["capabilities"]
    before = copy.deepcopy(caps)
    caps[0]["title"] = "tampered"
    assert CONNECTOR.capabilities() == before


def test_invoke_rejects_unknown_capability_and_non_object(settings, monkeypatch):
    monkeypatch.setenv("ZABBIX_API_URL", settings.api_url)
    monkeypatch.setenv("ZABBIX_API_TOKEN", settings.api_token or "")
    monkeypatch.setenv("ZABBIX_ACPS_AUDIT_FILE", str(settings.audit_file))
    monkeypatch.setenv("ZABBIX_ACPS_LOCAL_ROLE", settings.local_role)
    with pytest.raises(ConnectorInputError):
        CONNECTOR.invoke("zabbix.acps.not-a-capability", {})
    with pytest.raises(ConnectorInputError):
        CONNECTOR.invoke("zabbix.acps.host.list", [])


def test_acps_ref_loader_accepts_manifest_after_registry_extension():
    contract = pytest.importorskip("acps_refactored.native_runtime.connector_contract")
    ids = contract.CONNECTOR_IDS
    if hasattr(ids, "union"):
        extended = ids.union({"zabbix.acps"})
    else:
        extended = set(ids) | {"zabbix.acps"}
    original = contract.CONNECTOR_IDS
    contract.CONNECTOR_IDS = extended
    try:
        loaded = contract.load_manifests([str(MANIFEST_PATH)])
    finally:
        contract.CONNECTOR_IDS = original
    assert len(loaded) == 1
    assert loaded[0].connector_id == "zabbix.acps"
    assert loaded[0].capability_count == 32
    assert loaded[0].connector.capabilities() == list(loaded[0].capabilities)
