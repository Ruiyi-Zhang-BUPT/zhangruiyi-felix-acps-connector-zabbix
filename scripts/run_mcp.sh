#!/bin/zsh
# Start the DSH-facing Streamable HTTP MCP bridge.
# Usage: scripts/run_mcp.sh [ENV_FILE]
set -euo pipefail
ROOT="$(cd "$(dirname "${0:A}")/.." && pwd)"
ENV_FILE="${1:-$HOME/.config/zabbix-acps/env}"
if [[ -f "$ENV_FILE" ]]; then
  set -a
  source "$ENV_FILE"
  set +a
fi
HOST="${ZABBIX_ACPS_MCP_HOST:-127.0.0.1}"
PORT="${ZABBIX_ACPS_MCP_PORT:-8765}"
cd "$ROOT"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
exec "$ROOT/.venv/bin/python" -m zabbix_acps serve --transport streamable-http --host "$HOST" --port "$PORT"
