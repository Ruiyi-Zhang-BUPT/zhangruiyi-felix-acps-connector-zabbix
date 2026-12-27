from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "zabbix_acps", *args],
        cwd=str(ROOT), env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True, text=True, timeout=30,
    )


def test_cli_manifest_token_hash_and_audit_verify(tmp_path):
    from zabbix_acps.audit import AuditLog

    manifest = _run("manifest")
    assert manifest.returncode == 0, manifest.stderr
    assert json.loads(manifest.stdout)["connector_id"] == "zabbix.acps"

    digest = _run("token-hash", "--token", "My-Token")
    assert digest.returncode == 0
    assert digest.stdout.strip() == hashlib.sha256(b"My-Token").hexdigest()

    ledger_path = tmp_path / "audit.jsonl"
    AuditLog(ledger_path).append(
        principal="p", role="viewer", capability="c", permission="monitor.read",
        decision="allow", reason="OK", params_digest="sha256:x", result_digest="sha256:y",
        duration_ms=1.0, trace_id="t",
    )
    verify = _run("audit", "verify", "--file", str(ledger_path))
    assert verify.returncode == 0, verify.stderr
    assert json.loads(verify.stdout)["ok"] is True


def test_cli_has_no_mcp_serve_command():
    result = _run("serve")
    assert result.returncode == 2
    assert "invalid choice" in result.stderr
