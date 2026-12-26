from __future__ import annotations

import json
from pathlib import Path

import pytest

from zabbix_acps.errors import ConnectorInputError, AuthorizationError
from zabbix_acps.service import ZabbixService
from zabbix_acps.settings import Settings
from tests.conftest import base_env


def test_status_and_whoami_report_principal_and_permissions(fake_zabbix, settings):
    svc = ZabbixService(settings)
    status = svc.invoke("zabbix.acps.server.status", {})
    assert status["zabbix"]["version"] == "8.0.1"
    assert status["principal"]["name"] == "local-test"
    assert status["principal"]["role"] == "administrator"
    assert status["connector"]["id"] == "zabbix.acps"
    assert "test-api-token" not in json.dumps(status)

    ident = svc.invoke("zabbix.acps.whoami", {})
    assert ident["name"] == "local-test"
    assert ident["role"] == "administrator"
    assert "admin.write" in ident["permissions"]


def test_policy_describe_lists_roles_without_secrets(fake_zabbix, settings):
    svc = ZabbixService(settings)
    out = svc.invoke("zabbix.acps.policy.describe", {})
    assert set(out["roles"]) == {"viewer", "responder", "operator", "administrator"}
    assert "monitor.read" in out["roles"]["viewer"]["permissions"]
    assert "monitor.write" not in out["roles"]["viewer"]["permissions"]
    text = json.dumps(out)
    assert "test-api-token" not in text


def test_audit_recent_and_verify_only_for_administrator(fake_zabbix, settings):
    svc = ZabbixService(settings)
    svc.invoke("zabbix.acps.server.status", {})
    svc.invoke("zabbix.acps.host.list", {"limit": 1})
    recent = svc.invoke("zabbix.acps.audit.recent", {"limit": 5})
    assert recent["count"] >= 1
    assert any(r["capability"] == "zabbix.acps.host.list" for r in recent["records"])
    verified = svc.invoke("zabbix.acps.audit.verify", {})
    assert verified["ok"] is True and verified["count"] >= 2

    viewer = ZabbixService(Settings.from_env(base_env(fake_zabbix, settings.audit_file.parent / "v", ZABBIX_ACPS_LOCAL_ROLE="viewer")))
    with pytest.raises(AuthorizationError):
        viewer.invoke("zabbix.acps.audit.recent", {"limit": 1})
    with pytest.raises(AuthorizationError):
        viewer.invoke("zabbix.acps.audit.verify", {})


def test_audit_recent_validates_limit(fake_zabbix, settings):
    svc = ZabbixService(settings)
    with pytest.raises(ConnectorInputError):
        svc.invoke("zabbix.acps.audit.recent", {"limit": 0})
    with pytest.raises(ConnectorInputError):
        svc.invoke("zabbix.acps.audit.recent", {"limit": 101})
