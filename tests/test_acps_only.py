"""v0.2.0 guard: the active connector speaks ACPs only and has no MCP surface."""
from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_pyproject_has_no_runtime_dependencies_and_no_mcp_package():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())
    project = data["project"]
    assert project["version"] == "0.2.0"
    assert project["dependencies"] == []
    assert "mcp" not in project["dependencies"]
    extras = project.get("optional-dependencies", {})
    assert extras.get("test") == ["pytest>=8,<9"]


def test_no_mcp_server_module_command_script_or_dependency_files_active():
    assert not (ROOT / "src/zabbix_acps/mcp_server.py").exists()
    assert not (ROOT / "scripts/run_mcp.sh").exists()
    active_python = list((ROOT / "src").rglob("*.py")) + list((ROOT / "scripts").glob("*.py"))
    for path in active_python:
        text = path.read_text(encoding="utf-8")
        assert "import mcp" not in text and "from mcp" not in text, path
        assert "mcp_server" not in text, path


def test_connector_import_never_loads_mcp_modules():
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    code = (
        "import sys; import zabbix_acps.catalog, zabbix_acps.connector, zabbix_acps.cli; "
        "bad=[m for m in sys.modules if m=='mcp' or m.startswith('mcp.')]; "
        "assert not bad, bad"
    )
    result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr


def test_manifest_is_v0_2_0_acps_only():
    import json

    manifest = json.loads((ROOT / "acps-connector.json").read_text())
    assert manifest["version"] == "0.2.0"
    assert manifest["connector_id"] == "zabbix.acps"
    assert len(manifest["capabilities"]) == 32
