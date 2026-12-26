from __future__ import annotations

import hashlib
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from zabbix_acps.audit import AuditLog
from zabbix_acps.auth import AuthManager
from zabbix_acps.errors import AuthenticationError, ConnectorInputError
from zabbix_acps.rbac import (
    ROLE_PERMISSIONS,
    is_blocked_method,
    permission_for_method,
    role_has,
)
from zabbix_acps.settings import Settings


def _bearer_settings(fake_zabbix, tmp_path):
    from tests.conftest import base_env

    token = "agent-token-123"
    principals = [
        {"name": "viewer-bot", "role": "viewer", "token_sha256": hashlib.sha256(token.encode()).hexdigest()},
        {"name": "admin-bot", "role": "administrator", "token_sha256": hashlib.sha256(b"admin-token").hexdigest()},
    ]
    env = base_env(
        fake_zabbix,
        tmp_path,
        ZABBIX_ACPS_AUTH_MODE="bearer",
        ZABBIX_ACPS_PRINCIPALS_JSON=json.dumps(principals),
        ZABBIX_ACPS_LOCAL_ROLE="viewer",
    )
    return Settings.from_env(env), token


def test_loopback_authentication_is_local_only(fake_zabbix, settings, tmp_path):
    from tests.conftest import base_env

    am = AuthManager(settings)
    p = am.authenticate(remote_host="127.0.0.1", transport="http")
    assert p.name == "local-test" and p.role == "administrator"
    with pytest.raises(AuthenticationError):
        am.authenticate(remote_host="203.0.113.5", transport="http")
    stdio = am.authenticate(remote_host=None, transport="stdio")
    assert stdio.name == "local-test"


def test_bearer_mode_accepts_hash_matched_token_only(fake_zabbix, tmp_path):
    settings, token = _bearer_settings(fake_zabbix, tmp_path)
    am = AuthManager(settings)
    p = am.authenticate(bearer_token=token, remote_host="203.0.113.5", transport="http")
    assert (p.name, p.role) == ("viewer-bot", "viewer")
    with pytest.raises(AuthenticationError):
        am.authenticate(bearer_token="wrong", remote_host="203.0.113.5", transport="http")
    with pytest.raises(AuthenticationError):
        am.authenticate(bearer_token=None, remote_host="127.0.0.1", transport="http")


def test_role_permission_matrix():
    assert role_has("viewer", "monitor.read")
    assert not role_has("viewer", "incident.respond")
    assert role_has("responder", "incident.respond")
    assert not role_has("responder", "monitor.write")
    assert role_has("operator", "monitor.write")
    assert not role_has("operator", "admin.read")
    assert not role_has("operator", "audit.read")
    assert role_has("administrator", "admin.write")
    assert role_has("administrator", "audit.read")
    assert set(ROLE_PERMISSIONS) == {"viewer", "responder", "operator", "administrator"}


def test_api_method_classification_is_deny_by_default_and_sane():
    assert permission_for_method("host.get") == "monitor.read"
    assert permission_for_method("host.create") == "monitor.write"
    assert permission_for_method("event.acknowledge") == "incident.respond"
    assert permission_for_method("maintenance.create") == "monitor.write"
    assert permission_for_method("user.get") == "admin.read"
    assert permission_for_method("user.create") == "admin.write"
    assert permission_for_method("settings.update") == "admin.write"
    assert permission_for_method("apiinfo.version") == "monitor.read"
    assert permission_for_method("configuration.export") == "admin.read"
    for blocked in ("user.login", "user.logout", "user.checkauthentication"):
        assert is_blocked_method(blocked)
    with pytest.raises(ConnectorInputError):
        permission_for_method("made.up.method")


def test_all_232_catalog_methods_are_classified():
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "src/zabbix_acps/data/api_methods_8.0.json"
    methods = json.loads(path.read_text())["methods"]
    assert len(methods) == 232
    for method in methods:
        if is_blocked_method(method):
            continue
        assert permission_for_method(method)


def test_audit_chain_append_verify_and_recent(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    for i in range(3):
        log.append(
            principal="alice",
            role="viewer",
            capability="zabbix.acps.host.list",
            permission="monitor.read",
            decision="allow",
            reason="OK",
            params_digest="sha256:aaa",
            result_digest="sha256:bbb",
            duration_ms=1.25,
            trace_id=f"trace-{i}",
        )
    result = log.verify()
    assert result["ok"] is True
    assert result["count"] == 3
    assert result["first_bad_seq"] is None
    records = [json.loads(line) for line in path.read_text().splitlines()]
    assert [r["seq"] for r in records] == [1, 2, 3]
    assert records[0]["prev_hash"] == "0" * 64
    assert records[1]["prev_hash"] == records[0]["hash"]
    assert records[2]["prev_hash"] == records[1]["hash"]
    assert "alice" in path.read_text()
    assert "payload-not-allowed" not in path.read_text()
    assert (path.stat().st_mode & 0o777) == 0o600
    recent = log.recent(limit=2)
    assert [r["seq"] for r in recent] == [2, 3]


def test_audit_verify_detects_content_edit(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    for i in range(3):
        log.append(principal="p", role="viewer", capability="c", permission="monitor.read", decision="allow",
                   reason="OK", params_digest="x", result_digest="y", duration_ms=1.0, trace_id=f"t{i}")
    lines = path.read_text().splitlines()
    lines[1] = lines[1].replace('"decision": "allow"', '"decision": "deny"')
    path.write_text("\n".join(lines) + "\n")
    result = log.verify()
    assert result["ok"] is False
    assert result["first_bad_seq"] == 2


def test_audit_verify_detects_deleted_middle_line(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    for i in range(3):
        log.append(principal="p", role="viewer", capability="c", permission="monitor.read", decision="allow",
                   reason="OK", params_digest="x", result_digest="y", duration_ms=1.0, trace_id=f"t{i}")
    lines = path.read_text().splitlines()
    path.write_text("\n".join([lines[0], lines[2]]) + "\n")
    result = log.verify()
    assert result["ok"] is False
    assert result["first_bad_seq"] == 3


def test_audit_concurrent_appends_remain_one_valid_chain(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)

    def append(i):
        log.append(principal="p", role="viewer", capability="c", permission="monitor.read", decision="allow",
                   reason="OK", params_digest="x", result_digest="y", duration_ms=1.0, trace_id=f"t{i}")

    with ThreadPoolExecutor(max_workers=8) as ex:
        list(ex.map(append, range(24)))
    result = log.verify()
    assert result["ok"] is True and result["count"] == 24
    seqs = [json.loads(l)["seq"] for l in path.read_text().splitlines()]
    assert seqs == list(range(1, 25))
