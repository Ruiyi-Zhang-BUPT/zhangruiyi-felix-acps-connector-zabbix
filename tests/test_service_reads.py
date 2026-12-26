from __future__ import annotations

import json
from pathlib import Path

import pytest

from zabbix_acps.errors import AuthorizationError, ConnectorInputError
from zabbix_acps.service import ZabbixService
from zabbix_acps.settings import Settings
from tests.conftest import base_env, iso_epoch

READ_ROUTES = [
    ("zabbix.acps.host.list", "host.get", "hosts", {}),
    ("zabbix.acps.hostgroup.list", "hostgroup.get", "hostgroups", {}),
    ("zabbix.acps.item.list", "item.get", "items", {}),
    ("zabbix.acps.trigger.list", "trigger.get", "triggers", {}),
    ("zabbix.acps.problem.list", "problem.get", "problems", {}),
    ("zabbix.acps.event.list", "event.get", "events", {}),
    ("zabbix.acps.alert.list", "alert.get", "alerts", {}),
    ("zabbix.acps.template.list", "template.get", "templates", {}),
    ("zabbix.acps.maintenance.list", "maintenance.get", "maintenances", {}),
    ("zabbix.acps.map.list", "map.get", "maps", {}),
    ("zabbix.acps.graph.list", "graph.get", "graphs", {}),
    ("zabbix.acps.dashboard.list", "dashboard.get", "dashboards", {}),
    ("zabbix.acps.proxy.list", "proxy.get", "proxies", {}),
    ("zabbix.acps.service.list", "service.get", "services", {}),
    ("zabbix.acps.sla.list", "sla.get", "slas", {}),
    ("zabbix.acps.user.list", "user.get", "users", {}),
    ("zabbix.acps.auditlog.list", "auditlog.get", "auditlogs", {}),
]


@pytest.mark.parametrize("capability,method,key,payload", READ_ROUTES)
def test_curated_read_routes_to_expected_zabbix_method(fake_zabbix, settings, capability, method, key, payload):
    fake_zabbix.responses[method] = [{"itemid": "1"}]
    svc = ZabbixService(settings)
    result = svc.invoke(capability, payload)
    call = fake_zabbix.last(method)
    assert call["authorization"] == "Bearer test-api-token"
    assert result["count"] == 1
    assert result[key] == [{"itemid": "1"}]
    assert result["trace_id"]
    assert isinstance(call["params"], dict)
    assert call["params"]["limit"] == 100


def test_host_list_filters_and_projection(fake_zabbix, settings):
    svc = ZabbixService(settings)
    result = svc.invoke("zabbix.acps.host.list", {
        "hostids": ["10084"],
        "groupids": ["2"],
        "search": "zabbix",
        "status": 0,
        "limit": 10,
    })
    params = fake_zabbix.last("host.get")["params"]
    assert params["hostids"] == ["10084"]
    assert params["groupids"] == ["2"]
    assert params["search"] == {"name": "zabbix", "host": "zabbix"}
    assert params["searchByAny"] is True
    assert params["filter"] == {"status": 0}
    assert params["limit"] == 10
    assert "hostid" in params["output"]
    assert params["selectInterfaces"]
    assert result["count"] == 1


def test_hostgroup_and_item_search_shape(fake_zabbix, settings):
    svc = ZabbixService(settings)
    svc.invoke("zabbix.acps.hostgroup.list", {"search": "Linux", "limit": 5})
    assert fake_zabbix.last("hostgroup.get")["params"]["search"] == {"name": "Linux"}
    assert fake_zabbix.last("hostgroup.get")["params"]["limit"] == 5
    svc.invoke("zabbix.acps.item.list", {
        "hostids": ["10084"], "search": "CPU", "value_type": 0, "limit": 5,
    })
    params = fake_zabbix.last("item.get")["params"]
    assert params["search"] == {"name": "CPU", "key_": "CPU"}
    assert params["searchByAny"] is True
    assert params["filter"] == {"value_type": 0}
    assert params["hostids"] == ["10084"]
    assert params["limit"] == 5


def test_trigger_problem_event_filters(fake_zabbix, settings):
    svc = ZabbixService(settings)
    svc.invoke("zabbix.acps.trigger.list", {
        "hostids": ["10084"], "only_true": True, "min_severity": 3, "limit": 10,
    })
    p = fake_zabbix.last("trigger.get")["params"]
    assert p["hostids"] == ["10084"] and p["only_true"] is True and p["min_severity"] == 3
    svc.invoke("zabbix.acps.problem.list", {
        "groupids": ["2"], "severities": [4, 5], "acknowledged": False, "limit": 20,
    })
    p = fake_zabbix.last("problem.get")["params"]
    assert p["groupids"] == ["2"] and p["severities"] == [4, 5]
    assert p["acknowledged"] is False and p["limit"] == 20
    svc.invoke("zabbix.acps.event.list", {
        "hostids": ["10084"], "time_from": "2026-12-27T00:00:00+08:00",
        "time_to": "2026-12-28T00:00:00+08:00", "severities": [3], "limit": 10,
    })
    p = fake_zabbix.last("event.get")["params"]
    assert p["time_from"] == iso_epoch("2026-12-27T00:00:00+08:00")
    assert p["time_till"] == iso_epoch("2026-12-28T00:00:00+08:00")
    assert p["severities"] == [3] and p["limit"] == 10


def test_history_get_auto_discovers_value_type(fake_zabbix, settings):
    fake_zabbix.responses["item.get"] = [{"itemid": "303", "value_type": "0"}]
    fake_zabbix.responses["history.get"] = [
        {"itemid": "303", "clock": "1766707200", "ns": "0", "value": "0.5"}
    ]
    svc = ZabbixService(settings)
    result = svc.invoke("zabbix.acps.history.get", {
        "itemids": ["303"], "limit": 2,
        "time_from": "2026-12-27T00:00:00+08:00",
    })
    item_call = fake_zabbix.last("item.get")
    assert item_call["params"]["itemids"] == ["303"]
    history_call = fake_zabbix.last("history.get")
    assert history_call["params"]["history"] == 0
    assert history_call["params"]["itemids"] == ["303"]
    assert history_call["params"]["limit"] == 2
    assert history_call["params"]["time_from"] == iso_epoch("2026-12-27T00:00:00+08:00")
    assert result["count"] == 1 and result["history"][0]["value"] == "0.5"


def test_history_get_uses_explicit_value_type_without_discovery(fake_zabbix, settings):
    svc = ZabbixService(settings)
    svc.invoke("zabbix.acps.history.get", {"itemids": ["303"], "value_type": 3, "limit": 5})
    assert fake_zabbix.calls("item.get") == []
    assert fake_zabbix.last("history.get")["params"]["history"] == 3


def test_history_get_mixed_value_types_are_queried_separately(fake_zabbix, settings):
    fake_zabbix.responses["item.get"] = [
        {"itemid": "303", "value_type": "0"},
        {"itemid": "304", "value_type": "3"},
    ]
    def hist(params):
        return [{"itemid": params["itemids"][0], "clock": "10", "value": "1"}]
    fake_zabbix.responses["history.get"] = hist
    svc = ZabbixService(settings)
    result = svc.invoke("zabbix.acps.history.get", {"itemids": ["303", "304"], "limit": 10})
    calls = fake_zabbix.calls("history.get")
    assert sorted(c["params"]["history"] for c in calls) == [0, 3]
    assert result["count"] == 2


def test_trend_get_route(fake_zabbix, settings):
    fake_zabbix.responses["trend.get"] = [{"itemid": "303", "clock": "10", "value_avg": "0.5"}]
    svc = ZabbixService(settings)
    result = svc.invoke("zabbix.acps.trend.get", {
        "itemids": ["303"], "time_from": "2026-12-27T00:00:00+08:00", "limit": 5,
    })
    p = fake_zabbix.last("trend.get")["params"]
    assert p["itemids"] == ["303"] and p["limit"] == 5
    assert p["time_from"] == iso_epoch("2026-12-27T00:00:00+08:00")
    assert result["count"] == 1 and result["trends"][0]["value_avg"] == "0.5"


@pytest.mark.parametrize("payload", [
    {"limit": 0},
    {"limit": 501},
    {"limit": "10"},
    {"limit": True},
    {"hostids": ["abc"]},
    {"unknown_field": 1},
    {"search": ""},
])
def test_invalid_read_inputs_fail_before_network(fake_zabbix, settings, payload):
    svc = ZabbixService(settings)
    with pytest.raises(ConnectorInputError):
        svc.invoke("zabbix.acps.host.list", payload)
    assert fake_zabbix.calls("host.get") == []


def test_viewer_can_read_but_not_admin_read(fake_zabbix, tmp_path):
    svc = ZabbixService(Settings.from_env(base_env(fake_zabbix, tmp_path, ZABBIX_ACPS_LOCAL_ROLE="viewer")))
    assert svc.invoke("zabbix.acps.host.list", {})["count"] == 1
    with pytest.raises(AuthorizationError) as exc_info:
        svc.invoke("zabbix.acps.user.list", {})
    assert exc_info.value.reason_code == "PERMISSION_DENIED"
    assert fake_zabbix.calls("user.get") == []


def test_audit_denial_is_recorded_without_payload(fake_zabbix, tmp_path):
    env = base_env(fake_zabbix, tmp_path, ZABBIX_ACPS_LOCAL_ROLE="viewer")
    svc = ZabbixService(Settings.from_env(env))
    with pytest.raises(AuthorizationError):
        svc.invoke("zabbix.acps.event.acknowledge", {"eventids": ["1"], "message": "secret-sentinel-value"})
    audit_file = Path(env["ZABBIX_ACPS_AUDIT_FILE"])
    records = [json.loads(line) for line in audit_file.read_text().splitlines()]
    assert records[-1]["decision"] == "deny"
    assert records[-1]["capability"] == "zabbix.acps.event.acknowledge"
    assert records[-1]["permission"] == "incident.respond"
    assert "secret-sentinel-value" not in audit_file.read_text()
    assert fake_zabbix.calls("event.acknowledge") == []
