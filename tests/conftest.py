from __future__ import annotations

import copy
import json
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

import pytest

from zabbix_acps.settings import Settings


class FakeZabbix:
    """Small JSON-RPC 2.0 fixture that records every HTTP request."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.responses: dict[str, Any] = {}
        self.errors: dict[str, dict[str, Any]] = {}
        self.http_errors: dict[str, int] = {}
        self.allowed_tokens = {"test-api-token", "session-token-1"}
        self.username = "Admin"
        self.password = "synthetic-password"
        self.valid_credentials = True
        self.big_response_bytes: int | None = None
        self._lock = threading.Lock()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):  # noqa: A003
                return

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length)
                try:
                    req = json.loads(raw.decode("utf-8"))
                except Exception:
                    self.send_response(400)
                    self.end_headers()
                    return
                authorization = self.headers.get("Authorization")
                with fake._lock:
                    fake.requests.append(
                        {
                            "path": self.path,
                            "authorization": authorization,
                            "jsonrpc": req.get("jsonrpc"),
                            "method": req.get("method"),
                            "params": copy.deepcopy(req.get("params")),
                            "id": req.get("id"),
                            "content_type": self.headers.get("Content-Type"),
                            "user_agent": self.headers.get("User-Agent"),
                        }
                    )
                method = req.get("method")
                if method in fake.http_errors:
                    body = b'{"error":"fixture http failure"}'
                    self.send_response(fake.http_errors[method])
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if fake.big_response_bytes is not None and method not in (
                    "apiinfo.version",
                    "user.login",
                ):
                    body = b"x" * fake.big_response_bytes
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if method == "apiinfo.version":
                    fake._send(self, req, result="8.0.1")
                    return
                if method == "user.login":
                    params = req.get("params") or {}
                    if (
                        fake.valid_credentials
                        and params.get("username") == fake.username
                        and params.get("password") == fake.password
                    ):
                        fake._send(self, req, result="session-token-1")
                    else:
                        fake._send(
                            self,
                            req,
                            error={
                                "code": -32500,
                                "message": "Login name or password is incorrect.",
                            },
                        )
                    return
                if method == "user.logout":
                    fake._send(self, req, result=True)
                    return
                if authorization not in {f"Bearer {t}" for t in fake.allowed_tokens}:
                    fake._send(
                        self,
                        req,
                        error={"code": -32500, "message": "Not authorised."},
                    )
                    return
                if method in fake.errors:
                    fake._send(self, req, error=fake.errors[method])
                    return
                if method in fake.responses:
                    value = fake.responses[method]
                    if callable(value):
                        value = value(req.get("params"))
                    fake._send(self, req, result=copy.deepcopy(value))
                    return
                if method == "host.get":
                    fake._send(
                        self,
                        req,
                        result=[
                            {
                                "hostid": "10084",
                                "host": "Zabbix server",
                                "name": "Zabbix server",
                            }
                        ],
                    )
                    return
                if method == "item.get":
                    fake._send(
                        self,
                        req,
                        result=[{"itemid": "303", "value_type": "0"}],
                    )
                    return
                fake._send(self, req, result=[])

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._httpd.server_address[1]
        self.path = "/api_jsonrpc.php"
        self.url = f"http://127.0.0.1:{self.port}{self.path}"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    @staticmethod
    def _send(handler: BaseHTTPRequestHandler, req: dict[str, Any], *, result: Any = None, error: Any = None):
        payload: dict[str, Any] = {"jsonrpc": "2.0", "id": req.get("id")}
        if error is not None:
            payload["error"] = error
        else:
            payload["result"] = result
        body = json.dumps(payload).encode("utf-8")
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)

    def start(self):
        self._thread.start()
        return self

    def close(self):
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=5)

    def calls(self, method: str) -> list[dict[str, Any]]:
        return [r for r in self.requests if r["method"] == method]

    def last(self, method: str) -> dict[str, Any]:
        calls = self.calls(method)
        assert calls, f"no call recorded for {method}"
        return calls[-1]


@pytest.fixture
def fake_zabbix():
    server = FakeZabbix().start()
    try:
        yield server
    finally:
        server.close()


def base_env(fake_zabbix: FakeZabbix, tmp_path: Path, **overrides: str) -> dict[str, str]:
    env = {
        "ZABBIX_API_URL": fake_zabbix.url,
        "ZABBIX_API_TOKEN": "test-api-token",
        "ZABBIX_ACPS_AUDIT_FILE": str(tmp_path / "audit.jsonl"),
        "ZABBIX_ACPS_AUTH_MODE": "loopback",
        "ZABBIX_ACPS_LOCAL_ROLE": "administrator",
        "ZABBIX_ACPS_LOCAL_PRINCIPAL": "local-test",
        "ZABBIX_ACPS_TIMEOUT_SECONDS": "2",
    }
    for key, value in overrides.items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


@pytest.fixture
def settings(fake_zabbix, tmp_path):
    return Settings.from_env(base_env(fake_zabbix, tmp_path))


@pytest.fixture
def make_service(settings):
    from zabbix_acps.service import ZabbixService

    def _make(env_overrides: dict[str, str] | None = None, fake_zabbix=None, tmp_path=None):
        if env_overrides is not None:
            nonlocal_settings = Settings.from_env(env_overrides)
            return ZabbixService(nonlocal_settings)
        return ZabbixService(settings)

    return _make


def iso_epoch(value: str) -> int:
    return int(datetime.fromisoformat(value).timestamp())
