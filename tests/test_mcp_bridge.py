from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from tests.conftest import base_env

ROOT = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def _mcp_http_server(fake_zabbix, tmp_path, role="administrator", env_extra: dict[str, str] | None = None, bind_host: str = "127.0.0.1"):
    port = _free_port()
    env = {**os.environ, **base_env(fake_zabbix, tmp_path, ZABBIX_ACPS_LOCAL_ROLE=role)}
    if env_extra:
        env.update(env_extra)
    env["PYTHONPATH"] = str(ROOT / "src")
    proc = subprocess.Popen(
        [sys.executable, "-m", "zabbix_acps", "serve", "--transport", "streamable-http",
         "--host", bind_host, "--port", str(port)],
        cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        deadline = time.time() + 20
        while time.time() < deadline:
            if proc.poll() is not None:
                out = (proc.stdout.read() if proc.stdout else "") + (proc.stderr.read() if proc.stderr else "")
                raise AssertionError(f"MCP server exited early: {out[-3000:]}")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise AssertionError("MCP server did not start listening")
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


async def _session_calls(url: str, calls: list[tuple[str, dict]], headers: dict[str, str] | None = None):
    import httpx
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    # macOS system proxies must not capture a loopback test connection.
    async with httpx.AsyncClient(trust_env=False, timeout=30.0, headers=headers) as http_client:
        async with streamable_http_client(url, http_client=http_client) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                listed = await session.list_tools()
                tools = [{"name": t.name, "title": t.title, "description": t.description, "inputSchema": t.inputSchema} for t in listed.tools]
                results = []
                for name, arguments in calls:
                    results.append(await session.call_tool(name, arguments))
                return tools, results


def test_mcp_http_lists_tools_and_calls_governed_core(fake_zabbix, tmp_path):
    with _mcp_http_server(fake_zabbix, tmp_path) as url:
        tools, results = asyncio.run(_session_calls(url, [
            ("zabbix_acps_whoami", {}),
            ("zabbix_acps_server_status", {}),
            ("zabbix_acps_host_list", {"limit": 1}),
        ]))
    assert len(tools) == 32
    names = {tool["name"] for tool in tools}
    assert "zabbix_acps_whoami" in names and "zabbix_acps_api_call" in names
    assert all("inputSchema" in tool and isinstance(tool["inputSchema"], dict) for tool in tools)
    manifest = json.loads((ROOT / "acps-connector.json").read_text())
    by_name = {"zabbix_acps_" + c["id"].removeprefix("zabbix.acps.").replace(".", "_"): c for c in manifest["capabilities"]}
    for tool in tools:
        assert tool["inputSchema"] == by_name[tool["name"]]["input_schema"]

    def payload(result):
        assert result.isError is not True, result.content
        return json.loads(result.content[0].text)

    whoami, status, hosts = [payload(r) for r in results]
    assert whoami["name"] == "local-test" and whoami["role"] == "administrator"
    assert status["zabbix"]["version"] == "8.0.1"
    assert hosts["count"] == 1 and hosts["hosts"][0]["hostid"] == "10084"
    assert fake_zabbix.last("host.get")["params"]["limit"] == 1


def test_mcp_http_viewer_denial_is_an_error_and_audited(fake_zabbix, tmp_path):
    with _mcp_http_server(fake_zabbix, tmp_path, role="viewer") as url:
        tools, results = asyncio.run(_session_calls(url, [
            ("zabbix_acps_host_list", {"limit": 1}),
            ("zabbix_acps_event_acknowledge", {"eventids": ["1"]}),
        ]))
    assert len(tools) == 32
    assert results[0].isError is not True
    assert results[1].isError is True
    error = json.loads(results[1].content[0].text)
    assert error["error_type"] == "AuthorizationError"
    assert "PERMISSION_DENIED" in error["message"] or "incident.respond" in error["message"]
    assert fake_zabbix.calls("event.acknowledge") == []
    ledger = [json.loads(line) for line in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert any(r["decision"] == "deny" and r["capability"] == "zabbix.acps.event.acknowledge" for r in ledger)



def test_mcp_http_rejects_foreign_host_and_origin(fake_zabbix, tmp_path):
    import httpx

    payload = {
        "jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {},
    }
    accept = "application/json, text/event-stream"
    with _mcp_http_server(fake_zabbix, tmp_path) as url:
        netloc = url.split("://", 1)[1].split("/", 1)[0]
        allowed_origin = f"http://{netloc}"
        with httpx.Client(trust_env=False, timeout=10.0) as client:
            # Browser DNS-rebinding probe: attacker hostname in Host and Origin, no credential.
            forged = client.post(url, json=payload, headers={
                "Host": "evil.example", "Origin": "http://evil.example", "Accept": accept,
            })
            assert forged.status_code == 421
            assert "Invalid Host header" in forged.text
            # Valid Host header with a foreign browser Origin is refused too.
            foreign_origin = client.post(url, json=payload, headers={
                "Origin": "http://evil.example", "Accept": accept,
            })
            assert foreign_origin.status_code == 403
            assert "Invalid Origin header" in foreign_origin.text
            # The legitimate loopback Origin passes the transport boundary.
            allowed = client.post(url, json=payload, headers={
                "Origin": allowed_origin, "Accept": accept,
            })
            assert allowed.status_code == 200
    assert fake_zabbix.requests == []


def test_mcp_http_bearer_mode_checks_token_and_ignores_local_role(fake_zabbix, tmp_path):
    import hashlib

    token = "valid-viewer-token"
    principals = json.dumps([
        {"name": "viewer-bot", "role": "viewer",
         "token_sha256": hashlib.sha256(token.encode()).hexdigest()}
    ])
    with _mcp_http_server(
        fake_zabbix, tmp_path, role="administrator",
        env_extra={"ZABBIX_ACPS_AUTH_MODE": "bearer",
                   "ZABBIX_ACPS_PRINCIPALS_JSON": principals},
    ) as url:
        _, valid = asyncio.run(_session_calls(
            url, [("zabbix_acps_whoami", {})], headers={"Authorization": f"Bearer {token}"},
        ))
        _, missing = asyncio.run(_session_calls(url, [("zabbix_acps_host_list", {"limit": 1})]))
        _, wrong = asyncio.run(_session_calls(
            url, [("zabbix_acps_host_list", {"limit": 1})], headers={"Authorization": "Bearer wrong"},
        ))
    assert valid[0].isError is not True
    whoami = json.loads(valid[0].content[0].text)
    assert (whoami["name"], whoami["role"]) == ("viewer-bot", "viewer")
    assert missing[0].isError is True and wrong[0].isError is True
    errors = [json.loads(r.content[0].text) for r in (missing[0], wrong[0])]
    assert all(e["error_type"] == "AuthenticationError" for e in errors)
    assert fake_zabbix.calls("host.get") == []



def test_mcp_http_wildcard_bearer_bind_accepts_normal_host_with_token(fake_zabbix, tmp_path):
    import hashlib

    token = "valid-viewer-token"
    principals = json.dumps([
        {"name": "viewer-bot", "role": "viewer",
         "token_sha256": hashlib.sha256(token.encode()).hexdigest()}
    ])
    with _mcp_http_server(
        fake_zabbix, tmp_path, role="administrator", bind_host="0.0.0.0",
        env_extra={"ZABBIX_ACPS_AUTH_MODE": "bearer",
                   "ZABBIX_ACPS_PRINCIPALS_JSON": principals},
    ) as url:
        _, valid = asyncio.run(_session_calls(
            url, [("zabbix_acps_whoami", {})], headers={"Authorization": f"Bearer {token}"},
        ))
    assert valid[0].isError is not True
    assert json.loads(valid[0].content[0].text)["role"] == "viewer"


def test_non_loopback_http_bind_requires_bearer_mode(fake_zabbix, tmp_path):
    from zabbix_acps.errors import ConnectorError
    from zabbix_acps.mcp_server import serve
    from zabbix_acps.service import ZabbixService
    from zabbix_acps.settings import Settings
    import pytest

    service = ZabbixService(Settings.from_env(base_env(fake_zabbix, tmp_path)))
    with pytest.raises(ConnectorError):
        serve(transport="streamable-http", host="0.0.0.0", port=1, service=service)


async def _stdio_calls(server_env: dict[str, str], calls: list[tuple[str, dict]]):
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "zabbix_acps", "serve", "--transport", "stdio"],
        env=server_env,
        cwd=str(ROOT),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = await session.list_tools()
            results = []
            for name, arguments in calls:
                results.append(await session.call_tool(name, arguments))
            return len(listed.tools), results


def test_mcp_stdio_lists_and_calls(fake_zabbix, tmp_path):
    env = {**os.environ, **base_env(fake_zabbix, tmp_path, ZABBIX_ACPS_LOCAL_ROLE="viewer")}
    env["PYTHONPATH"] = str(ROOT / "src")
    count, results = asyncio.run(_stdio_calls(env, [
        ("zabbix_acps_whoami", {}),
        ("zabbix_acps_host_list", {"limit": 1}),
    ]))
    assert count == 32
    assert all(result.isError is not True for result in results)
    whoami = json.loads(results[0].content[0].text)
    assert whoami["role"] == "viewer"
    hosts = json.loads(results[1].content[0].text)
    assert hosts["count"] == 1


def test_cli_manifest_token_hash_and_audit_verify(tmp_path):
    from zabbix_acps.audit import AuditLog

    manifest = subprocess.run(
        [sys.executable, "-m", "zabbix_acps", "manifest"],
        cwd=str(ROOT), env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True, text=True, timeout=30,
    )
    assert manifest.returncode == 0, manifest.stderr
    assert json.loads(manifest.stdout)["connector_id"] == "zabbix.acps"

    digest = subprocess.run(
        [sys.executable, "-m", "zabbix_acps", "token-hash", "--token", "My-Token"],
        cwd=str(ROOT), env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True, text=True, timeout=30,
    )
    assert digest.returncode == 0
    import hashlib
    assert digest.stdout.strip() == hashlib.sha256(b"My-Token").hexdigest()

    ledger_path = tmp_path / "audit.jsonl"
    AuditLog(ledger_path).append(
        principal="p", role="viewer", capability="c", permission="monitor.read",
        decision="allow", reason="OK", params_digest="sha256:x", result_digest="sha256:y",
        duration_ms=1.0, trace_id="t",
    )
    verify = subprocess.run(
        [sys.executable, "-m", "zabbix_acps", "audit", "verify", "--file", str(ledger_path)],
        cwd=str(ROOT), env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True, text=True, timeout=30,
    )
    assert verify.returncode == 0, verify.stderr
    assert json.loads(verify.stdout)["ok"] is True
