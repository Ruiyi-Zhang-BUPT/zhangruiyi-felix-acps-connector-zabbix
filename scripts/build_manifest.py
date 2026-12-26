#!/usr/bin/env python3
"""Regenerate acps-connector.json from src/zabbix_acps/catalog.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from zabbix_acps.catalog import build_manifest  # noqa: E402


def main() -> int:
    target = ROOT / "acps-connector.json"
    document = build_manifest()
    target.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {target} ({len(document['capabilities'])} capabilities)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
