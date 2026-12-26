#!/usr/bin/env python3
"""Live acceptance against the Kali Lab Zabbix 8.0.1 service.

Reads the connector env file (default ~/.config/zabbix-acps/env) without
printing secrets.  Outputs only counts/ids/statuses and writes evidence JSON.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from zabbix_acps.audit import AuditLog  # noqa: E402
from zabbix_acps.errors import AuthorizationError, ConnectorError, ZabbixAPIError  # noqa: E402
from zabbix_acps.service import ZabbixService  # noqa: E402
from zabbix_acps.settings import Settings  # noqa: E402

DEFAULT_ENV_FILE = Path.home() / ".config/zabbix-acps/env"
EVIDENCE_DIR = ROOT / "docs/evidence/live"
STATE_FILE = EVIDENCE_DIR / "maintenance-state.json"
RESULTS_FILE = EVIDENCE_DIR / "live-results.json"


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def service_for(env: dict[str, str], role: str) -> ZabbixService:
    settings = Settings.from_env({**env, "ZABBIX_ACPS_LOCAL_ROLE": role})
    return ZabbixService(dataclasses.replace(settings, local_role=role))


def shape_check(result: dict[str, Any]) -> dict[str, Any]:
    """Small, secret-free summary of a connector response."""
    return {
        "count": result.get("count"),
        "ids": [row.get("hostid") or row.get("groupid") or row.get("itemid") or row.get("eventid")
                for row in (result.get("hosts") or result.get("hostgroups") or result.get("items")
                            or result.get("problems") or [])][:5],
        "trace_id": result.get("trace_id"),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", default=os.environ.get("ZABBIX_ACPS_ENV_FILE", str(DEFAULT_ENV_FILE)))
    parser.add_argument("--state-file", default=str(STATE_FILE))
    parser.add_argument("--results-file", default=str(RESULTS_FILE))
    parser.add_argument("--skip-maintenance", action="store_true")
    parser.add_argument("--check-persisted", action="store_true")
    args = parser.parse_args()

    env = read_env_file(Path(args.env_file).expanduser())
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    observed: dict[str, Any] = {"started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "checks": {}}
    checks = observed["checks"]

    admin = service_for(env, "administrator")
    status = admin.invoke("zabbix.acps.server.status", {})
    checks["status"] = {
        "zabbix_version": status["zabbix"]["version"],
        "principal": status["principal"],
        "connector": status["connector"],
        "config_origin": status["config"]["api_url_origin"],
        "auth_method": status["config"]["auth_method"],
    }
    print("status:", checks["status"])

    reads: dict[str, dict[str, Any]] = {}
    hosts_for_fields: list[dict[str, Any]] = []
    maps_for_fields: list[dict[str, Any]] = []
    for cap, payload in [
        ("host.list", {"limit": 5}),
        ("hostgroup.list", {"limit": 20}),
        ("item.list", {"limit": 5}),
        ("trigger.list", {"limit": 5}),
        ("problem.list", {"limit": 5}),
        ("event.list", {"limit": 5}),
        ("template.list", {"limit": 5}),
        ("maintenance.list", {"limit": 5}),
        ("map.list", {"limit": 5}),
        ("dashboard.list", {"limit": 5}),
        ("user.list", {"limit": 5}),
        ("auditlog.list", {"limit": 5}),
    ]:
        result = admin.invoke("zabbix.acps." + cap, payload)
        reads[cap] = shape_check(result)
        if cap == "host.list":
            hosts_for_fields = result.get("hosts", [])
        elif cap == "map.list":
            maps_for_fields = result.get("maps", [])
        print("read", cap, reads[cap]["count"])
    checks["reads"] = reads
    checks["field_checks"] = {
        "hosts_with_hostgroups": sum(1 for h in hosts_for_fields if h.get("hostgroups")),
        "maintenances_with_hostgroups": None,
        "maps_with_sysmapid": sum(1 for m in maps_for_fields if m.get("sysmapid") is not None),
        "map_sample": [{"sysmapid": m.get("sysmapid"), "name": m.get("name")}
                       for m in maps_for_fields[:3]],
    }
    print("field_checks:", checks["field_checks"])

    methods = admin.invoke("zabbix.acps.api.methods", {})
    checks["api_methods"] = {"count": methods["count"], "total": methods["total"]}
    print("api.methods:", checks["api_methods"])

    hosts = admin.invoke("zabbix.acps.host.list", {"limit": 5})["hosts"]
    item_ids = [str(item["itemid"]) for item in admin.invoke("zabbix.acps.item.list", {"limit": 5})["items"]]
    if item_ids:
        for cap in ("history.get", "trend.get"):
            result = admin.invoke("zabbix.acps." + cap, {"itemids": item_ids, "limit": 5})
            checks[cap] = {"count": result["count"]}
            print(cap, result["count"])

    # RBAC: viewer reads OK, viewer write denied; operator maintenance write allowed.
    viewer = service_for(env, "viewer")
    checks["rbac_viewer_read"] = viewer.invoke("zabbix.acps.host.list", {"limit": 1})["count"]
    try:
        viewer.invoke("zabbix.acps.event.acknowledge", {"eventids": ["1"]})
    except AuthorizationError as exc:
        checks["rbac_viewer_denied"] = {"error": type(exc).__name__, "reason_code": exc.reason_code}
        print("rbac viewer denied as expected:", exc.reason_code)
    else:
        raise SystemExit("FAIL: viewer was allowed to acknowledge events")

    # Responder roundtrip on a real unacknowledged problem, then restore it.
    responder = service_for(env, "responder")
    problems = admin.invoke("zabbix.acps.problem.list", {"limit": 20})["problems"]
    target = next(
        (p for p in problems
         if str(p.get("acknowledged")) == "0" and str(p.get("r_eventid")) in {"0", ""}),
        None,
    )
    if target is not None:
        eventid = str(target["eventid"])
        responder.invoke("zabbix.acps.event.acknowledge", {
            "eventids": [eventid], "action": "acknowledge",
            "message": "zabbix-acps live acceptance message (reverted after check)",
        })
        after_ack = next(
            (p for p in admin.invoke("zabbix.acps.problem.list", {"limit": 20})["problems"]
             if p.get("eventid") == eventid), None,
        )
        responder.invoke("zabbix.acps.event.acknowledge", {
            "eventids": [eventid], "action": "unacknowledge",
        })
        after_unack = next(
            (p for p in admin.invoke("zabbix.acps.problem.list", {"limit": 20})["problems"]
             if p.get("eventid") == eventid), None,
        )
        checks["event_acknowledge"] = {
            "eventid": eventid,
            "acknowledged_after_ack": after_ack.get("acknowledged") if after_ack else None,
            "acknowledged_after_unack": after_unack.get("acknowledged") if after_unack else None,
        }
        print("event acknowledge roundtrip:", checks["event_acknowledge"])
        if not after_ack or str(after_ack.get("acknowledged")) != "1":
            raise SystemExit("FAIL: acknowledgement did not stick")
        if not after_unack or str(after_unack.get("acknowledged")) != "0":
            raise SystemExit("FAIL: unacknowledgement did not restore state")
    else:
        checks["event_acknowledge"] = {"skipped": "no unacknowledged problem available"}

    if not args.skip_maintenance and not args.check_persisted:
        operator = service_for(env, "operator")
        state_path = Path(args.state_file)
        state: dict[str, Any] = json.loads(state_path.read_text()) if state_path.exists() else {}
        if state.get("maintenanceid"):
            try:
                operator.invoke("zabbix.acps.maintenance.delete", {"maintenanceids": [state["maintenanceid"]]})
                print("cleaned up previous live maintenance")
            except ConnectorError:
                pass
        groupids = [str(h["hostgroups"][0]["groupid"]) for h in hosts if h.get("hostgroups")]
        if not groupids:
            groupids = [row["groupid"] for row in admin.invoke("zabbix.acps.hostgroup.list", {"limit": 1})["hostgroups"]]
        stamp = time.strftime("%Y%m%d-%H%M%S")
        name = f"zabbix-acps-live-verification-{stamp}"
        created = operator.invoke("zabbix.acps.maintenance.create", {
            "name": name,
            "description": "Live acceptance verification window for zabbix.acps connector",
            "groupids": [groupids[0]],
            "duration_seconds": 1800,
        })
        print("maintenance.create response keys:", sorted(created.keys()))
        maint_id = created.get("maintenanceids", [None])[0]
        if not maint_id:
            print("create result object:", json.dumps(created)[:500])
            raise SystemExit("FAIL: no maintenanceid returned")
        state = {"maintenanceid": str(maint_id), "name": name, "groupid": groupids[0],
                 "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        state_path.write_text(json.dumps(state, indent=2) + "\n")
        checks["maintenance_create"] = state

        updated = operator.invoke("zabbix.acps.maintenance.update", {
            "maintenanceid": str(maint_id), "description": "Updated by zabbix.acps live acceptance",
        })
        checks["maintenance_update"] = {"keys": sorted(updated.keys()), "trace_id": updated.get("trace_id")}
        listed = admin.invoke("zabbix.acps.maintenance.list", {"maintenanceids": [str(maint_id)]})
        checks["maintenance_found_after_create"] = [m["name"] for m in listed["maintenances"]]
        checks["field_checks"]["maintenances_with_hostgroups"] = sum(
            1 for m in listed["maintenances"] if m.get("hostgroups")
        )
        print("maintenance lifecycle:", state["maintenanceid"], checks["maintenance_found_after_create"])
    elif args.check_persisted:
        state = json.loads(Path(args.state_file).read_text())
        listed = admin.invoke("zabbix.acps.maintenance.list", {"maintenanceids": [state["maintenanceid"]]})
        checks["maintenance_persisted_after_restart"] = {
            "maintenanceid": state["maintenanceid"],
            "found": [m["name"] for m in listed["maintenances"]],
        }
        print("maintenance persisted:", checks["maintenance_persisted_after_restart"])

    verified = admin.invoke("zabbix.acps.audit.verify", {})
    checks["audit_verify"] = verified
    print("audit verify:", {k: verified.get(k) for k in ("ok", "count", "first_bad_seq")})
    if not verified.get("ok"):
        raise SystemExit("FAIL: audit chain did not verify")

    observed["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    observed["ok"] = True
    results_path = Path(args.results_file)
    existing: dict[str, Any] = {}
    if results_path.exists():
        try:
            existing = json.loads(results_path.read_text())
        except json.JSONDecodeError:
            existing = {}
    existing.update(observed)
    results_path.write_text(json.dumps(existing, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
