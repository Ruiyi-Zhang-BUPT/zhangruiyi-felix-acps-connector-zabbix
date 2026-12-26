"""Command line interface for the Zabbix ACPs connector."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from .audit import AuditLog
from .catalog import build_manifest
from .errors import ConnectorError
from .mcp_server import serve
from .service import ZabbixService
from .settings import Settings


def _print_json(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2, default=str))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="zabbix-acps", description="Zabbix ACPs connector")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("manifest", help="print the ACPs-R manifest")

    serve_parser = sub.add_parser("serve", help="serve capabilities over MCP")
    serve_parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="streamable-http")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8765)

    audit_parser = sub.add_parser("audit", help="inspect the connector audit ledger")
    audit_sub = audit_parser.add_subparsers(dest="audit_command", required=True)
    verify_parser = audit_sub.add_parser("verify")
    verify_parser.add_argument("--file", default=None)
    recent_parser = audit_sub.add_parser("recent")
    recent_parser.add_argument("--file", default=None)
    recent_parser.add_argument("--limit", type=int, default=20)

    status_parser = sub.add_parser("status", help="print non-secret connector status")
    status_parser.add_argument("capability", nargs="?", default="zabbix.acps.server.status")
    call_parser = sub.add_parser("call", help="invoke a capability with a JSON payload")
    call_parser.add_argument("capability")
    call_parser.add_argument("payload", nargs="?", default="{}")
    hash_parser = sub.add_parser("token-hash", help="print SHA-256 digest for a bearer token read from stdin")
    hash_parser.add_argument("--token", default=None)

    args = parser.parse_args(argv)

    if args.command == "manifest":
        _print_json(build_manifest())
        return 0
    if args.command == "serve":
        try:
            serve(transport=args.transport, host=args.host, port=args.port)
        except ConnectorError as exc:
            print(f"zabbix-acps: {exc}", file=sys.stderr)
            return 2
        return 0
    if args.command == "audit":
        # Audit inspection must not require Zabbix credentials.
        import os
        from pathlib import Path

        path = args.file or os.environ.get("ZABBIX_ACPS_AUDIT_FILE") or \
            os.path.expanduser("~/.local/state/zabbix-acps/audit.jsonl")
        ledger = AuditLog(Path(path))
        if args.audit_command == "verify":
            result = ledger.verify()
            _print_json(result)
            return 0 if result["ok"] else 1
        _print_json({"records": ledger.recent(limit=args.limit)})
        return 0
    if args.command == "token-hash":
        import hashlib

        token = args.token if args.token is not None else sys.stdin.readline().rstrip("\n")
        print(hashlib.sha256(token.encode("utf-8")).hexdigest())
        return 0

    # status / call need settings and a service.
    try:
        service = ZabbixService(Settings.from_env())
        if args.command == "call":
            try:
                payload = json.loads(args.payload)
            except json.JSONDecodeError:
                print("zabbix-acps: payload must be valid JSON", file=sys.stderr)
                return 2
            result = service.invoke(args.capability, payload)
        else:
            result = service.invoke(args.capability, {})
        _print_json(result)
        return 0
    except ConnectorError as exc:
        print(f"zabbix-acps: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
