"""Environment-driven configuration with credential-safe repr."""

from __future__ import annotations

import ipaddress
import json
import os
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlsplit, urlunsplit

from .errors import ConnectorUnavailableError
from .rbac import ROLE_PERMISSIONS

DEFAULT_AUDIT_FILE = "~/.local/state/zabbix-acps/audit.jsonl"
_DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")


def _fail(message: str) -> ConnectorUnavailableError:
    return ConnectorUnavailableError(message)


def is_loopback_host(host: str | None) -> bool:
    """Recognise localhost and every IP loopback literal."""
    if host is None:
        return False
    host = host.strip().strip("[]").lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def normalize_api_url(raw: str) -> str:
    """Validate the Zabbix API endpoint and append the conventional path.

    The caller supplies either the full ``.../api_jsonrpc.php`` endpoint or an
    origin.  Plain HTTP is accepted only for loopback hosts (local labs).
    Embedded credentials, query strings and fragments are refused.
    """
    if not isinstance(raw, str) or not raw.strip():
        raise _fail("ZABBIX_API_URL must be a non-empty http(s) URL")
    parts = urlsplit(raw.strip())
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise _fail("ZABBIX_API_URL must be an absolute http(s) URL")
    if parts.username or parts.password:
        raise _fail("ZABBIX_API_URL must not contain embedded credentials")
    if parts.query or parts.fragment:
        raise _fail("ZABBIX_API_URL must not contain a query or fragment")
    host = parts.hostname
    if parts.scheme == "http" and not is_loopback_host(host):
        raise _fail("ZABBIX_API_URL must use https unless it targets a loopback host")
    path = parts.path or "/"
    if path in {"", "/"}:
        path = "/api_jsonrpc.php"
    elif not path.endswith("/api_jsonrpc.php"):
        raise _fail("ZABBIX_API_URL path must end with /api_jsonrpc.php")
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


@dataclass(frozen=True)
class PrincipalCredential:
    """A bearer principal. Only the token digest is stored."""

    name: str
    role: str
    token_sha256: str = field(repr=False)


def _parse_principals(raw: str) -> tuple[PrincipalCredential, ...]:
    try:
        data = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as exc:
        raise _fail("ZABBIX_ACPS_PRINCIPALS_JSON is not valid JSON") from exc
    if not isinstance(data, list):
        raise _fail("bearer principals must be a JSON list")
    principals: list[PrincipalCredential] = []
    seen: set[str] = set()
    for item in data:
        if not isinstance(item, dict):
            raise _fail("each bearer principal must be a JSON object")
        name = item.get("name")
        role = item.get("role")
        digest = item.get("token_sha256")
        if not isinstance(name, str) or not name.strip() or len(name) > 80:
            raise _fail("each bearer principal needs a name (1-80 chars)")
        if role not in ROLE_PERMISSIONS:
            raise _fail(f"unknown role for bearer principal {name!r}")
        if not isinstance(digest, str) or not _DIGEST_RE.fullmatch(digest.lower()):
            raise _fail(f"principal {name!r} token_sha256 must be a 64-char hex SHA-256")
        name = name.strip()
        if name in seen:
            raise _fail(f"duplicate bearer principal name: {name!r}")
        seen.add(name)
        principals.append(PrincipalCredential(name=name, role=role, token_sha256=digest.lower()))
    if not principals:
        raise _fail("bearer mode requires at least one principal")
    return tuple(principals)


def _parse_bool(value: str | None, *, default: bool, name: str) -> bool:
    if value is None or value == "":
        return default
    lowered = value.strip().lower()
    if lowered in {"1", "true", "yes", "on"}:
        return True
    if lowered in {"0", "false", "no", "off"}:
        return False
    raise _fail(f"{name} must be a boolean (1/0, true/false)")


def _env(env: Mapping[str, str], name: str, default: str = "") -> str:
    value = env.get(name)
    return default if value is None else value


@dataclass(frozen=True)
class Settings:
    api_url: str
    api_token: str | None = field(default=None, repr=False)
    username: str | None = field(default=None, repr=False)
    password: str | None = field(default=None, repr=False)
    verify_tls: bool = True
    ca_bundle: str | None = None
    timeout_seconds: float = 20.0
    max_response_bytes: int = 4_000_000
    audit_file: Path = field(default_factory=lambda: Path(DEFAULT_AUDIT_FILE).expanduser())
    auth_mode: str = "loopback"
    principals: tuple[PrincipalCredential, ...] = field(default=(), repr=False)
    local_principal: str = "local"
    local_role: str = "viewer"
    max_result_chars: int = 1_000_000

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        source: Mapping[str, str] = os.environ if env is None else env
        api_url = normalize_api_url(_env(source, "ZABBIX_API_URL"))
        token_raw = _env(source, "ZABBIX_API_TOKEN").strip()
        username = _env(source, "ZABBIX_USERNAME").strip()
        password = _env(source, "ZABBIX_PASSWORD")
        if token_raw and (username or password):
            raise _fail("configure either ZABBIX_API_TOKEN or ZABBIX_USERNAME/ZABBIX_PASSWORD, not both")
        if not token_raw and not (username and password):
            raise _fail("Zabbix credentials are not configured: set ZABBIX_API_TOKEN or ZABBIX_USERNAME and ZABBIX_PASSWORD")

        timeout_raw = _env(source, "ZABBIX_ACPS_TIMEOUT_SECONDS", "20").strip()
        try:
            timeout_seconds = float(timeout_raw)
        except ValueError as exc:
            raise _fail("ZABBIX_ACPS_TIMEOUT_SECONDS must be a number") from exc
        if not 0 < timeout_seconds <= 300:
            raise _fail("ZABBIX_ACPS_TIMEOUT_SECONDS must be between 0 and 300")

        max_response_raw = _env(source, "ZABBIX_ACPS_MAX_RESPONSE_BYTES", str(4_000_000)).strip()
        try:
            max_response_bytes = int(max_response_raw)
        except ValueError as exc:
            raise _fail("ZABBIX_ACPS_MAX_RESPONSE_BYTES must be an integer") from exc
        if not 1_000 <= max_response_bytes <= 64_000_000:
            raise _fail("ZABBIX_ACPS_MAX_RESPONSE_BYTES must be between 1000 and 64000000")

        auth_mode = _env(source, "ZABBIX_ACPS_AUTH_MODE", "loopback").strip().lower()
        if auth_mode not in {"loopback", "bearer"}:
            raise _fail("ZABBIX_ACPS_AUTH_MODE must be 'loopback' or 'bearer'")
        local_role = _env(source, "ZABBIX_ACPS_LOCAL_ROLE", "viewer").strip()
        if local_role not in ROLE_PERMISSIONS:
            raise _fail(f"unknown ZABBIX_ACPS_LOCAL_ROLE: {local_role!r}")
        local_principal = _env(source, "ZABBIX_ACPS_LOCAL_PRINCIPAL", "local").strip() or "local"

        principals: tuple[PrincipalCredential, ...] = ()
        principals_raw = _env(source, "ZABBIX_ACPS_PRINCIPALS_JSON").strip()
        principals_file = _env(source, "ZABBIX_ACPS_PRINCIPALS_FILE").strip()
        if principals_file and not principals_raw:
            principals_path = Path(principals_file).expanduser()
            try:
                file_mode = stat.S_IMODE(principals_path.stat().st_mode)
                if file_mode & 0o077:
                    raise _fail("ZABBIX_ACPS_PRINCIPALS_FILE must not be accessible by group or others (chmod 600)")
                principals_raw = principals_path.read_text(encoding="utf-8")
            except OSError as exc:
                raise _fail("ZABBIX_ACPS_PRINCIPALS_FILE cannot be read") from exc
        if principals_raw:
            principals = _parse_principals(principals_raw)
        if auth_mode == "bearer" and not principals:
            raise _fail("bearer authentication requires ZABBIX_ACPS_PRINCIPALS_JSON or ZABBIX_ACPS_PRINCIPALS_FILE")

        audit_raw = _env(source, "ZABBIX_ACPS_AUDIT_FILE", DEFAULT_AUDIT_FILE).strip() or DEFAULT_AUDIT_FILE
        audit_file = Path(audit_raw).expanduser()

        ca_bundle = _env(source, "ZABBIX_CA_BUNDLE").strip() or None
        verify_tls = _parse_bool(_env(source, "ZABBIX_TLS_VERIFY") or None, default=True, name="ZABBIX_TLS_VERIFY")

        return cls(
            api_url=api_url,
            api_token=token_raw or None,
            username=username or None,
            password=password or None,
            verify_tls=verify_tls,
            ca_bundle=ca_bundle,
            timeout_seconds=timeout_seconds,
            max_response_bytes=max_response_bytes,
            audit_file=audit_file,
            auth_mode=auth_mode,
            principals=principals,
            local_principal=local_principal,
            local_role=local_role,
        )

    def public_summary(self) -> dict[str, Any]:
        """Non-secret configuration data safe for status responses."""
        parts = urlsplit(self.api_url)
        return {
            "api_url_origin": f"{parts.scheme}://{parts.netloc}",
            "auth_method": "api_token" if self.api_token else "username_password",
            "auth_mode": self.auth_mode,
            "local_principal": self.local_principal,
            "local_role": self.local_role,
            "timeout_seconds": self.timeout_seconds,
        }
