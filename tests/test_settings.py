from __future__ import annotations

import json
import hashlib
from pathlib import Path

import pytest

from zabbix_acps.errors import ConnectorUnavailableError
from zabbix_acps.settings import Settings


def test_from_env_parses_core_settings(fake_zabbix, tmp_path):
    from tests.conftest import base_env

    env = base_env(fake_zabbix, tmp_path)
    s = Settings.from_env(env)
    assert s.api_url == fake_zabbix.url
    assert s.api_token == "test-api-token"
    assert s.auth_mode == "loopback"
    assert s.local_role == "administrator"
    assert s.timeout_seconds == 2.0
    assert str(s.audit_file).endswith("audit.jsonl")
    # Secrets must not leak from repr.
    assert "test-api-token" not in repr(s)


def test_missing_api_url_is_unavailable(tmp_path, monkeypatch):
    env = {"ZABBIX_ACPS_AUDIT_FILE": str(tmp_path / "audit.jsonl")}
    with pytest.raises(ConnectorUnavailableError):
        Settings.from_env(env)


def test_http_non_loopback_is_refused(fake_zabbix, tmp_path):
    from tests.conftest import base_env

    env = base_env(fake_zabbix, tmp_path, ZABBIX_API_URL="http://example.com/api_jsonrpc.php")
    with pytest.raises(ConnectorUnavailableError):
        Settings.from_env(env)


def test_https_non_loopback_allowed(fake_zabbix, tmp_path):
    from tests.conftest import base_env

    env = base_env(fake_zabbix, tmp_path, ZABBIX_API_URL="https://example.com/api_jsonrpc.php")
    s = Settings.from_env(env)
    assert s.api_url.startswith("https://")


def test_api_url_origin_is_normalised(fake_zabbix, tmp_path):
    from tests.conftest import base_env

    env = base_env(fake_zabbix, tmp_path, ZABBIX_API_URL=f"http://127.0.0.1:{fake_zabbix.port}")
    s = Settings.from_env(env)
    assert s.api_url.endswith("/api_jsonrpc.php")


def test_requires_exactly_one_auth_method(fake_zabbix, tmp_path):
    from tests.conftest import base_env

    env = base_env(fake_zabbix, tmp_path)
    env.pop("ZABBIX_API_TOKEN")
    with pytest.raises(ConnectorUnavailableError):
        Settings.from_env(env)
    env.update(ZABBIX_USERNAME="Admin", ZABBIX_PASSWORD="synthetic-password")
    s = Settings.from_env(env)
    assert s.api_token is None and s.username == "Admin"
    assert "synthetic-password" not in repr(s)


def test_bearer_mode_requires_principals(fake_zabbix, tmp_path):
    from tests.conftest import base_env

    env = base_env(fake_zabbix, tmp_path, ZABBIX_ACPS_AUTH_MODE="bearer")
    with pytest.raises(ConnectorUnavailableError):
        Settings.from_env(env)


def test_bearer_principals_json_loads_digests(fake_zabbix, tmp_path):
    from tests.conftest import base_env

    token = "viewer-token"
    principals = [
        {"name": "viewer-bot", "role": "viewer", "token_sha256": hashlib.sha256(token.encode()).hexdigest()}
    ]
    env = base_env(
        fake_zabbix,
        tmp_path,
        ZABBIX_ACPS_AUTH_MODE="bearer",
        ZABBIX_ACPS_PRINCIPALS_JSON=json.dumps(principals),
    )
    s = Settings.from_env(env)
    assert s.auth_mode == "bearer"
    assert s.principals[0].name == "viewer-bot"
    assert s.principals[0].role == "viewer"
    assert token not in repr(s)


def test_unknown_local_role_is_refused(fake_zabbix, tmp_path):
    from tests.conftest import base_env

    env = base_env(fake_zabbix, tmp_path, ZABBIX_ACPS_LOCAL_ROLE="super-root")
    with pytest.raises(ConnectorUnavailableError):
        Settings.from_env(env)


def test_public_summary_has_proper_origin_and_no_secret(fake_zabbix, tmp_path):
    from tests.conftest import base_env

    s = Settings.from_env(base_env(fake_zabbix, tmp_path))
    summary = s.public_summary()
    assert summary["api_url_origin"] == f"http://127.0.0.1:{fake_zabbix.port}"
    assert "test-api-token" not in str(summary)
