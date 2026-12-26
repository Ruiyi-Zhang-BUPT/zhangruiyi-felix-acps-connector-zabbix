from __future__ import annotations

import json

import pytest

from zabbix_acps.client import ZabbixClient
from zabbix_acps.errors import ConnectorError, ZabbixAPIError
from zabbix_acps.settings import Settings


def test_version_is_unauthenticated_and_well_formed(fake_zabbix, settings):
    client = ZabbixClient(settings)
    assert client.version() == "8.0.1"
    req = fake_zabbix.last("apiinfo.version")
    assert req["authorization"] is None
    assert req["jsonrpc"] == "2.0"
    assert req["path"] == "/api_jsonrpc.php"
    assert req["content_type"].startswith("application/json-rpc")
    assert "zabbix-acps-connector/" in req["user_agent"]


def test_token_mode_sends_bearer_and_increments_ids(fake_zabbix, settings):
    client = ZabbixClient(settings)
    assert client.call("host.get", {"output": ["hostid"]}) == [
        {"hostid": "10084", "host": "Zabbix server", "name": "Zabbix server"}
    ]
    assert client.call("hostgroup.get", {"output": ["groupid"]}) == []
    host_call = fake_zabbix.last("host.get")
    assert host_call["authorization"] == "Bearer test-api-token"
    assert "auth" not in host_call["params"]
    ids = [c["id"] for c in fake_zabbix.requests]
    assert len(ids) == len(set(ids))
    assert all(isinstance(i, int) for i in ids)


def test_login_session_is_cached_and_used_as_bearer(fake_zabbix, tmp_path):
    from tests.conftest import base_env

    env = base_env(fake_zabbix, tmp_path)
    env.pop("ZABBIX_API_TOKEN")
    env.update(ZABBIX_USERNAME="Admin", ZABBIX_PASSWORD="synthetic-password")
    client = ZabbixClient(Settings.from_env(env))
    client.call("host.get", {})
    client.call("host.get", {})
    logins = fake_zabbix.calls("user.login")
    assert len(logins) == 1
    assert logins[0]["authorization"] is None
    assert logins[0]["params"] == {"username": "Admin", "password": "synthetic-password"}
    host_calls = fake_zabbix.calls("host.get")
    assert [c["authorization"] for c in host_calls] == ["Bearer session-token-1"] * 2


def test_login_failure_does_not_leak_password(fake_zabbix, tmp_path):
    from tests.conftest import base_env

    env = base_env(fake_zabbix, tmp_path)
    env.pop("ZABBIX_API_TOKEN")
    env.update(ZABBIX_USERNAME="Admin", ZABBIX_PASSWORD="wrong-secret-password")
    client = ZabbixClient(Settings.from_env(env))
    with pytest.raises(ZabbixAPIError) as exc_info:
        client.call("host.get", {})
    assert exc_info.value.method == "user.login"
    assert "wrong-secret-password" not in str(exc_info.value)


def test_api_error_exposes_code_and_method(fake_zabbix, settings):
    fake_zabbix.errors["host.get"] = {
        "code": -32500,
        "message": "Application error.",
        "data": "No permissions to referred object or it does not exist.",
    }
    client = ZabbixClient(settings)
    with pytest.raises(ZabbixAPIError) as exc_info:
        client.call("host.get", {"hostids": ["1"]})
    err = exc_info.value
    assert err.code == -32500
    assert err.method == "host.get"
    assert "Application error." in str(err)
    assert "No permissions" in str(err)


def test_http_error_is_connector_error(fake_zabbix, settings):
    fake_zabbix.http_errors["host.get"] = 502
    client = ZabbixClient(settings)
    with pytest.raises(ConnectorError) as exc_info:
        client.call("host.get", {})
    assert "502" in str(exc_info.value)


def test_malformed_json_response_is_refused(fake_zabbix, settings, monkeypatch):
    # A tiny validation of the response-shape path without a second server.
    assert callable(json.dumps)
    from zabbix_acps.client import _parse_rpc_body

    with pytest.raises(ConnectorError):
        _parse_rpc_body(b"not-json")


def test_id_mismatch_is_refused(fake_zabbix, settings):
    from zabbix_acps.client import _validate_rpc_response

    with pytest.raises(ConnectorError):
        _validate_rpc_response({"jsonrpc": "2.0", "id": 999, "result": "8.0.1"}, 1)
