"""Regression tests for the fresh-context 0.1.0 code review findings."""
from __future__ import annotations

import hashlib
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from zabbix_acps.audit import AuditLog
from zabbix_acps.client import ZabbixClient
from zabbix_acps.errors import AuthorizationError, ConnectorInputError, ConnectorUnavailableError, ZabbixTransportError
from zabbix_acps.rbac import permission_for_method
from zabbix_acps.service import ZabbixService
from zabbix_acps.settings import Settings
from zabbix_acps.validate import validate_payload
from tests.conftest import base_env


def _svc(fake_zabbix, tmp_path, role="administrator"):
    return ZabbixService(Settings.from_env(base_env(fake_zabbix, tmp_path, ZABBIX_ACPS_LOCAL_ROLE=role)))


def test_host_list_requests_8_0_select_host_groups(fake_zabbix, settings):
    fake_zabbix.responses["host.get"] = [
        {"hostid": "1", "host": "h1", "hostgroups": [{"groupid": "2", "name": "Linux"}]}
    ]
    result = _svc(fake_zabbix, settings.audit_file.parent / "h").invoke("zabbix.acps.host.list", {"limit": 1})
    params = fake_zabbix.last("host.get")["params"]
    assert params["selectHostGroups"] == ["groupid", "name"]
    assert "selectGroups" not in params
    assert result["hosts"][0]["hostgroups"] == [{"groupid": "2", "name": "Linux"}]


def test_maintenance_list_requests_8_0_select_host_groups(fake_zabbix, settings):
    fake_zabbix.responses["maintenance.get"] = [{"maintenanceid": "1", "hostgroups": [{"groupid": "2"}]}]
    result = _svc(fake_zabbix, settings.audit_file.parent / "m").invoke("zabbix.acps.maintenance.list", {})
    params = fake_zabbix.last("maintenance.get")["params"]
    assert params["selectHostGroups"] == ["groupid", "name"]
    assert "selectGroups" not in params
    assert result["maintenances"][0]["hostgroups"] == [{"groupid": "2"}]


def test_map_list_uses_sysmap_identifiers(fake_zabbix, settings):
    fake_zabbix.responses["map.get"] = [{"sysmapid": "7", "name": "Ops map"}]
    result = _svc(fake_zabbix, settings.audit_file.parent / "p").invoke(
        "zabbix.acps.map.list", {"mapids": ["7"], "limit": 3, "search": "Ops"}
    )
    params = fake_zabbix.last("map.get")["params"]
    assert params["sysmapids"] == ["7"] and "mapids" not in params
    assert "sysmapid" in params["output"] and "mapid" not in params["output"]
    assert params["limit"] == 3 and params["search"] == {"name": "Ops"}
    assert result["maps"][0]["sysmapid"] == "7"


def test_maintenance_update_duration_only_fetches_current_since(fake_zabbix, settings):
    fake_zabbix.responses["maintenance.get"] = [{"maintenanceid": "9", "active_since": "1800000000"}]
    fake_zabbix.responses["maintenance.update"] = {"maintenanceids": ["9"]}
    _svc(fake_zabbix, settings.audit_file.parent / "u").invoke(
        "zabbix.acps.maintenance.update", {"maintenanceid": "9", "duration_seconds": 7200}
    )
    p = fake_zabbix.last("maintenance.update")["params"]
    assert p["timeperiods"] == [{"period": 7200}]
    assert p["active_till"] == 1800007200
    assert fake_zabbix.last("maintenance.get")["params"]["maintenanceids"] == ["9"]


def test_maintenance_update_with_explicit_since_does_not_fetch(fake_zabbix, settings):
    _svc(fake_zabbix, settings.audit_file.parent / "u2").invoke(
        "zabbix.acps.maintenance.update",
        {"maintenanceid": "9", "duration_seconds": 300, "active_since": 1800000000},
    )
    assert fake_zabbix.calls("maintenance.get") == []
    assert fake_zabbix.last("maintenance.update")["params"]["active_till"] == 1800000300


def test_history_get_global_limit_across_value_types(fake_zabbix, settings):
    fake_zabbix.responses["item.get"] = [
        {"itemid": "1", "value_type": "0"},
        {"itemid": "2", "value_type": "3"},
    ]
    def hist(params):
        return [
            {"itemid": params["itemids"][0], "clock": str(100 + i), "ns": "0", "value": str(i)}
            for i in range(3)
        ]
    fake_zabbix.responses["history.get"] = hist
    result = _svc(fake_zabbix, settings.audit_file.parent / "l").invoke(
        "zabbix.acps.history.get", {"itemids": ["1", "2"], "limit": 2}
    )
    assert result["count"] == 2 and len(result["history"]) == 2
    clocks = [int(row["clock"]) for row in result["history"]]
    assert clocks == sorted(clocks, reverse=True) and clocks[0] == 102


def test_sensitive_reads_require_admin_but_curated_alert_list_still_works(fake_zabbix, tmp_path):
    viewer = _svc(fake_zabbix, tmp_path / "v", "viewer")
    for method in ("alert.get", "usermacro.get", "mediatype.get", "proxy.get", "httptest.get"):
        assert permission_for_method(method) == "admin.read"
    with pytest.raises(AuthorizationError):
        viewer.invoke("zabbix.acps.api.call", {"method": "alert.get", "params": {"output": "extend"}})
    assert fake_zabbix.calls("alert.get") == []
    fake_zabbix.responses["alert.get"] = []
    assert viewer.invoke("zabbix.acps.alert.list", {})["count"] == 0


def test_high_impact_operator_writes_are_administrator_only():
    for method in (
        "action.create", "mediatype.create", "report.create", "usermacro.createglobal",
        "history.clear", "discoveryrule.create", "httptest.create", "proxy.create",
        "script.execute", "correlation.create", "housekeeping.update",
    ):
        assert permission_for_method(method) == "admin.write", method
    for method in ("host.create", "hostgroup.update", "item.update", "template.create",
                   "graph.delete", "maintenance.create"):
        assert permission_for_method(method) == "monitor.write", method


def test_validator_rejects_unknown_type_and_trailing_newline(fake_zabbix, settings):
    with pytest.raises(ConnectorInputError):
        validate_payload({"type": "object", "properties": {"x": {"type": "invented"}}}, {"x": 1})
    with pytest.raises(ConnectorInputError):
        validate_payload(
            {"type": "object", "properties": {"x": {"type": "string", "pattern": "^[0-9]+$"}}},
            {"x": "123\n"},
        )


def test_principals_file_mode_is_enforced(fake_zabbix, tmp_path):
    digest = hashlib.sha256(b"viewer-token").hexdigest()
    principal_file = tmp_path / "principals.json"
    principal_file.write_text(json.dumps([
        {"name": "viewer-bot", "role": "viewer", "token_sha256": digest}
    ]))
    os.chmod(principal_file, 0o644)
    env = base_env(fake_zabbix, tmp_path, ZABBIX_ACPS_AUTH_MODE="bearer",
                   ZABBIX_ACPS_PRINCIPALS_FILE=str(principal_file))
    with pytest.raises(ConnectorUnavailableError):
        Settings.from_env(env)
    os.chmod(principal_file, 0o600)
    settings = Settings.from_env(env)
    assert settings.principals[0].name == "viewer-bot"


def test_audit_does_not_chmod_an_existing_parent_directory(tmp_path):
    parent = tmp_path / "shared"
    parent.mkdir()
    os.chmod(parent, 0o755)
    before = parent.stat().st_mode & 0o777
    log = AuditLog(parent / "audit.jsonl")
    log.append(principal="p", role="viewer", capability="c", permission=None,
               decision="allow", reason="OK", params_digest=None, result_digest=None,
               duration_ms=1.0, trace_id="t")
    assert (parent.stat().st_mode & 0o777) == before
    assert (log.path.stat().st_mode & 0o777) == 0o600


def test_oversized_response_really_hits_the_size_limit(fake_zabbix, tmp_path):
    env = base_env(fake_zabbix, tmp_path, ZABBIX_ACPS_MAX_RESPONSE_BYTES="1000")
    fake_zabbix.big_response_bytes = 2000
    client = ZabbixClient(Settings.from_env(env))
    with pytest.raises(ZabbixTransportError) as exc_info:
        client.call("host.get", {})
    assert "exceeds the configured size limit" in str(exc_info.value)


def test_redirect_is_not_followed(tmp_path):
    hits: list[str] = []

    class RedirectHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # noqa: A003
            return

        def do_POST(self):  # noqa: N802
            hits.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/steal")
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), RedirectHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        from types import SimpleNamespace

        port = server.server_address[1]
        placeholder = SimpleNamespace(url="http://127.0.0.1:1/api_jsonrpc.php")
        env = base_env(placeholder, tmp_path, ZABBIX_API_URL=f"http://127.0.0.1:{port}/api_jsonrpc.php",
                       ZABBIX_API_TOKEN="test-api-token")
        client = ZabbixClient(Settings.from_env(env))
        with pytest.raises(ZabbixTransportError) as exc_info:
            client.call("host.get", {})
        assert "302" in str(exc_info.value)
        assert hits == ["/api_jsonrpc.php"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_wiki_zero_result_search(fake_zabbix, settings):
    svc = ZabbixService(settings)
    result = svc.invoke("zabbix.acps.wiki.search", {"query": "zzzz-no-such-term-zzzz"})
    assert result["count"] == 0 and result["results"] == []
