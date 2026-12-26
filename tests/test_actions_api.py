from __future__ import annotations

import json
from pathlib import Path

import pytest

from zabbix_acps.errors import AuthorizationError, ConnectorInputError, ZabbixAPIError
from zabbix_acps.service import ZabbixService
from zabbix_acps.settings import Settings
from tests.conftest import base_env


def _svc(fake_zabbix, tmp_path, role: str) -> ZabbixService:
    return ZabbixService(Settings.from_env(base_env(fake_zabbix, tmp_path, ZABBIX_ACPS_LOCAL_ROLE=role)))


def test_event_acknowledge_maps_message_to_action_bits(fake_zabbix, settings):
    fake_zabbix.responses["event.acknowledge"] = {"eventids": ["1001"]}
    svc = ZabbixService(settings)
    result = svc.invoke("zabbix.acps.event.acknowledge", {
        "eventids": ["1001"], "action": "acknowledge", "message": "Investigated; mitigating.",
    })
    call = fake_zabbix.last("event.acknowledge")
    assert call["params"] == {"eventids": ["1001"], "action": 6, "message": "Investigated; mitigating."}
    assert result["eventids"] == ["1001"] and result["trace_id"]


@pytest.mark.parametrize("action,message,bitmask", [
    ("acknowledge", None, 2),
    ("unacknowledge", None, 16),
    ("close", None, 1),
    ("add_message", "note", 4),
])
def test_event_acknowledge_action_enum(fake_zabbix, settings, action, message, bitmask):
    svc = ZabbixService(settings)
    payload = {"eventids": ["42"], "action": action}
    if message is not None:
        payload["message"] = message
    svc.invoke("zabbix.acps.event.acknowledge", payload)
    assert fake_zabbix.last("event.acknowledge")["params"]["action"] == bitmask


def test_event_acknowledge_requires_message_for_add_message(fake_zabbix, settings):
    svc = ZabbixService(settings)
    with pytest.raises(ConnectorInputError):
        svc.invoke("zabbix.acps.event.acknowledge", {"eventids": ["42"], "action": "add_message"})
    assert fake_zabbix.calls("event.acknowledge") == []


def test_responder_can_acknowledge_but_viewer_cannot(fake_zabbix, tmp_path):
    responder = _svc(fake_zabbix, tmp_path, "responder")
    responder.invoke("zabbix.acps.event.acknowledge", {"eventids": ["7"]})
    assert fake_zabbix.calls("event.acknowledge")

    fake_zabbix.requests.clear()
    viewer = _svc(fake_zabbix, tmp_path / "viewer", "viewer")
    with pytest.raises(AuthorizationError):
        viewer.invoke("zabbix.acps.event.acknowledge", {"eventids": ["8"]})
    assert fake_zabbix.calls("event.acknowledge") == []


def test_maintenance_create_builds_timeperiods(fake_zabbix, settings):
    fake_zabbix.responses["maintenance.create"] = {"maintenanceids": ["9"]}
    svc = ZabbixService(settings)
    result = svc.invoke("zabbix.acps.maintenance.create", {
        "name": "patch window",
        "description": "upgrade",
        "groupids": ["2"],
        "active_since": 1800000000,
        "duration_seconds": 3600,
    })
    p = fake_zabbix.last("maintenance.create")["params"]
    assert p["name"] == "patch window"
    assert p["description"] == "upgrade"
    assert p["groups"] == [{"groupid": "2"}]
    assert p["active_since"] == 1800000000
    assert p["active_till"] == 1800003600
    assert p["timeperiods"] == [{"period": 3600}]
    assert p["maintenance_type"] == 0
    assert result["maintenanceids"] == ["9"]


def test_maintenance_create_requires_target(fake_zabbix, settings):
    svc = ZabbixService(settings)
    with pytest.raises(ConnectorInputError):
        svc.invoke("zabbix.acps.maintenance.create", {"name": "no target"})
    assert fake_zabbix.calls("maintenance.create") == []


def test_maintenance_create_accepts_explicit_timeperiods_and_till(fake_zabbix, settings):
    svc = ZabbixService(settings)
    svc.invoke("zabbix.acps.maintenance.create", {
        "name": "explicit",
        "hostids": ["10084"],
        "active_since": 1800000000,
        "active_till": 1800007200,
        "timeperiods": [{"period": 1800}],
    })
    p = fake_zabbix.last("maintenance.create")["params"]
    assert p["active_till"] == 1800007200
    assert p["timeperiods"] == [{"period": 1800}]
    assert p["hosts"] == [{"hostid": "10084"}]


def test_maintenance_update_and_delete_use_operator_permission(fake_zabbix, tmp_path):
    operator = _svc(fake_zabbix, tmp_path, "operator")
    operator.invoke("zabbix.acps.maintenance.update", {"maintenanceid": "9", "name": "renamed"})
    assert fake_zabbix.last("maintenance.update")["params"] == {"maintenanceid": "9", "name": "renamed"}
    operator.invoke("zabbix.acps.maintenance.delete", {"maintenanceids": ["9"]})
    assert fake_zabbix.last("maintenance.delete")["params"] == {"maintenanceids": ["9"]}

    viewer = _svc(fake_zabbix, tmp_path / "v", "viewer")
    with pytest.raises(AuthorizationError):
        viewer.invoke("zabbix.acps.maintenance.delete", {"maintenanceids": ["9"]})


def test_api_methods_catalog_filters_by_role(fake_zabbix, tmp_path):
    admin = _svc(fake_zabbix, tmp_path / "a", "administrator")
    out = admin.invoke("zabbix.acps.api.methods", {})
    assert out["count"] == 229
    assert out["total"] == 232
    by_name = {m["method"]: m for m in out["methods"]}
    assert by_name["host.get"]["permission"] == "monitor.read"
    assert by_name["user.create"]["permission"] == "admin.write"
    assert "user.login" not in by_name

    viewer = _svc(fake_zabbix, tmp_path / "v", "viewer")
    vout = viewer.invoke("zabbix.acps.api.methods", {"query": "host."})
    names = {m["method"] for m in vout["methods"]}
    assert "host.get" in names and "host.create" not in names
    assert "user.get" not in names


def test_api_call_allows_reader_but_denies_writer_for_viewer(fake_zabbix, tmp_path):
    viewer = _svc(fake_zabbix, tmp_path / "v", "viewer")
    result = viewer.invoke("zabbix.acps.api.call", {"method": "host.get", "params": {"limit": 1}})
    assert fake_zabbix.last("host.get")["params"] == {"limit": 1}
    assert result["result"][0]["hostid"] == "10084" and result["trace_id"]

    fake_zabbix.requests.clear()
    with pytest.raises(AuthorizationError) as exc_info:
        viewer.invoke("zabbix.acps.api.call", {"method": "host.create", "params": {"host": "x"}})
    assert exc_info.value.reason_code == "PERMISSION_DENIED"
    assert fake_zabbix.requests == []


def test_api_call_operator_and_admin_boundaries(fake_zabbix, tmp_path):
    operator = _svc(fake_zabbix, tmp_path / "o", "operator")
    operator.invoke("zabbix.acps.api.call", {"method": "host.create", "params": {"host": "x"}})
    assert fake_zabbix.calls("host.create")[-1]["params"] == {"host": "x"}
    with pytest.raises(AuthorizationError):
        operator.invoke("zabbix.acps.api.call", {"method": "user.create", "params": {}})
    assert fake_zabbix.calls("user.create") == []

    admin = _svc(fake_zabbix, tmp_path / "a", "administrator")
    admin.invoke("zabbix.acps.api.call", {"method": "user.create", "params": {}})
    assert fake_zabbix.calls("user.create")
    admin.invoke("zabbix.acps.api.call", {"method": "configuration.export", "params": {}})
    assert fake_zabbix.calls("configuration.export")


@pytest.mark.parametrize("method", ["user.login", "user.logout", "user.checkauthentication"])
def test_api_call_blocks_authentication_control_methods(fake_zabbix, settings, method):
    svc = ZabbixService(settings)
    with pytest.raises(ConnectorInputError):
        svc.invoke("zabbix.acps.api.call", {"method": method, "params": {}})
    assert fake_zabbix.calls(method) == []


def test_api_call_rejects_unknown_method_and_bad_params(fake_zabbix, settings):
    svc = ZabbixService(settings)
    with pytest.raises(ConnectorInputError):
        svc.invoke("zabbix.acps.api.call", {"method": "host.teleport", "params": {}})
    with pytest.raises(ConnectorInputError):
        svc.invoke("zabbix.acps.api.call", {"method": "host.get", "params": "nope"})
    assert fake_zabbix.requests == []


def test_api_error_is_recorded_and_raised(fake_zabbix, settings):
    fake_zabbix.errors["host.get"] = {"code": -32500, "message": "Application error."}
    svc = ZabbixService(settings)
    with pytest.raises(ZabbixAPIError):
        svc.invoke("zabbix.acps.api.call", {"method": "host.get", "params": {}})
    audit = Path(settings.audit_file).read_text().splitlines()
    assert json.loads(audit[-1])["decision"] == "error"
    assert json.loads(audit[-1])["reason"] == "PROVIDER_ERROR"
