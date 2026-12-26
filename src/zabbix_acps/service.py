"""The governed core: authenticate, validate, authorize, invoke, audit."""

from __future__ import annotations

import contextvars
import json
import time
import uuid
from datetime import datetime
from typing import Any, Callable

from .audit import AuditLog, canonical_digest
from .auth import AuthManager, Principal
from .catalog import (
    CAPABILITIES,
    CAPABILITY_BY_ID,
    CONNECTOR_ID,
    CONNECTOR_VERSION,
    CapabilitySpec,
)
from .client import ZabbixClient
from .errors import (
    AuthenticationError,
    AuthorizationError,
    ConnectorError,
    ConnectorInputError,
    ConnectorUnavailableError,
    ZabbixAPIError,
)
from .rbac import (
    all_api_methods,
    allowed_methods_for_role,
    policy_description,
    role_has,
    permission_for_method,
)
from .settings import Settings
from .validate import validate_payload
from .wiki import Wiki

_API_CALL = "zabbix.acps.api.call"
_API_METHODS = "zabbix.acps.api.methods"
_HISTORY_FIELDS = ["itemid", "clock", "ns", "value"]
_TREND_FIELDS = ["itemid", "clock", "num", "value_min", "value_avg", "value_max"]
_ACK_BITS = {"close": 1, "acknowledge": 2, "add_message": 4, "unacknowledge": 16}
_CURRENT_PRINCIPAL: contextvars.ContextVar[Principal | None] = contextvars.ContextVar(
    "zabbix_acps_principal", default=None
)


def _to_epoch(value: Any, field: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ConnectorInputError(f"{field} must be a Unix timestamp or ISO 8601 string")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise ConnectorInputError(f"{field} must not be empty")
        if text.isdigit():
            return int(text)
        candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
        try:
            return int(datetime.fromisoformat(candidate).timestamp())
        except ValueError as exc:
            raise ConnectorInputError(f"{field} is not a valid ISO 8601 time or Unix timestamp") from exc
    raise ConnectorInputError(f"{field} must be a Unix timestamp or ISO 8601 string")


def _optional_time(
    params: dict[str, Any], payload: dict[str, Any], field: str, api_field: str | None = None
) -> None:
    value = _to_epoch(payload.get(field), field)
    if value is not None:
        params[api_field or field] = value


def _copy_ids(params: dict[str, Any], payload: dict[str, Any], *fields: str) -> None:
    for field in fields:
        if payload.get(field) is not None:
            params[field] = list(payload[field])


class ZabbixService:
    """One connector instance bound to one configured Zabbix endpoint."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: ZabbixClient | None = None,
        auth: AuthManager | None = None,
        audit: AuditLog | None = None,
        wiki: Wiki | None = None,
    ) -> None:
        self.settings = settings
        self.client = client or ZabbixClient(settings)
        self.auth = auth or AuthManager(settings)
        self.audit = audit or AuditLog(settings.audit_file)
        self.wiki = wiki or Wiki()
        self._handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
            "zabbix.acps.server.status": self._handle_server_status,
            "zabbix.acps.whoami": self._handle_whoami,
            "zabbix.acps.policy.describe": self._handle_policy_describe,
            "zabbix.acps.audit.recent": self._handle_audit_recent,
            "zabbix.acps.audit.verify": self._handle_audit_verify,
            "zabbix.acps.api.methods": self._handle_api_methods,
            "zabbix.acps.api.call": self._handle_api_call,
            "zabbix.acps.wiki.search": self._handle_wiki_search,
            "zabbix.acps.wiki.read": self._handle_wiki_read,
            "zabbix.acps.host.list": self._handle_host_list,
            "zabbix.acps.hostgroup.list": self._handle_hostgroup_list,
            "zabbix.acps.item.list": self._handle_item_list,
            "zabbix.acps.history.get": self._handle_history_get,
            "zabbix.acps.trend.get": self._handle_trend_get,
            "zabbix.acps.trigger.list": self._handle_trigger_list,
            "zabbix.acps.problem.list": self._handle_problem_list,
            "zabbix.acps.event.list": self._handle_event_list,
            "zabbix.acps.alert.list": self._handle_alert_list,
            "zabbix.acps.template.list": self._handle_template_list,
            "zabbix.acps.maintenance.list": self._handle_maintenance_list,
            "zabbix.acps.map.list": self._handle_map_list,
            "zabbix.acps.graph.list": self._handle_graph_list,
            "zabbix.acps.dashboard.list": self._handle_dashboard_list,
            "zabbix.acps.proxy.list": self._handle_proxy_list,
            "zabbix.acps.service.list": self._handle_service_list,
            "zabbix.acps.sla.list": self._handle_sla_list,
            "zabbix.acps.user.list": self._handle_user_list,
            "zabbix.acps.auditlog.list": self._handle_auditlog_list,
            "zabbix.acps.event.acknowledge": self._handle_event_acknowledge,
            "zabbix.acps.maintenance.create": self._handle_maintenance_create,
            "zabbix.acps.maintenance.update": self._handle_maintenance_update,
            "zabbix.acps.maintenance.delete": self._handle_maintenance_delete,
        }

    # ------------------------------------------------------------------ audit
    def _record(
        self,
        *,
        principal: Principal | None,
        capability: str,
        permission: str | None,
        decision: str,
        reason: str,
        payload: Any,
        result: Any = None,
        duration_ms: float,
        trace_id: str,
    ) -> None:
        self.audit.append(
            principal=principal.name if principal else "anonymous",
            role=principal.role if principal else "anonymous",
            capability=capability,
            permission=permission,
            decision=decision,
            reason=reason,
            params_digest=canonical_digest(payload) if payload is not None else None,
            result_digest=canonical_digest(result) if result is not None else None,
            duration_ms=duration_ms,
            trace_id=trace_id,
        )

    def _best_effort_record(self, **kwargs: Any) -> None:
        try:
            self._record(**kwargs)
        except Exception:  # noqa: BLE001 - never mask the original failure
            pass

    # ------------------------------------------------------------------ invoke
    def invoke(
        self,
        capability_id: str,
        payload: Any,
        *,
        bearer_token: str | None = None,
        remote_host: str | None = None,
        transport: str = "local",
        trace_id: str | None = None,
    ) -> dict[str, Any]:
        """Authenticate, validate, authorize, dispatch and audit one call."""
        trace_id = trace_id or uuid.uuid4().hex
        started = time.perf_counter()
        principal: Principal | None = None
        try:
            principal = self.auth.authenticate(
                bearer_token=bearer_token, remote_host=remote_host, transport=transport
            )
        except AuthenticationError as exc:
            self._best_effort_record(
                principal=None, capability=str(capability_id), permission=None,
                decision="deny", reason=exc.reason_code, payload=payload,
                duration_ms=(time.perf_counter() - started) * 1000, trace_id=trace_id,
            )
            raise

        spec = CAPABILITY_BY_ID.get(capability_id) if isinstance(capability_id, str) else None
        permission: str | None = spec.permission if spec else None
        try:
            if spec is None:
                raise ConnectorInputError(f"unknown capability: {capability_id!r}")
            validate_payload(spec.input_schema, payload)
            if spec.permission == "dynamic":
                permission = permission_for_method(payload["method"])
            assert permission is not None
            if not role_has(principal.role, permission):
                raise AuthorizationError(
                    f"role {principal.role!r} lacks permission {permission!r} for {capability_id}",
                    reason_code="PERMISSION_DENIED",
                )
            handler = self._handlers[capability_id]
            context_token = _CURRENT_PRINCIPAL.set(principal)
            try:
                result = handler(payload)
            finally:
                _CURRENT_PRINCIPAL.reset(context_token)
            if not isinstance(result, dict):
                raise ConnectorError("capability handler returned a non-object result")
            result = dict(result)
            result.setdefault("trace_id", trace_id)
            self._record(
                principal=principal, capability=capability_id, permission=permission,
                decision="allow", reason="OK", payload=payload, result=result,
                duration_ms=(time.perf_counter() - started) * 1000, trace_id=trace_id,
            )
            return result
        except AuthorizationError as exc:
            self._best_effort_record(
                principal=principal, capability=str(capability_id), permission=permission,
                decision="deny", reason=exc.reason_code, payload=payload,
                duration_ms=(time.perf_counter() - started) * 1000, trace_id=trace_id,
            )
            raise
        except ConnectorInputError:
            self._best_effort_record(
                principal=principal, capability=str(capability_id), permission=permission,
                decision="error", reason="INVALID_INPUT", payload=payload,
                duration_ms=(time.perf_counter() - started) * 1000, trace_id=trace_id,
            )
            raise
        except ConnectorUnavailableError:
            self._best_effort_record(
                principal=principal, capability=str(capability_id), permission=permission,
                decision="error", reason="CAPABILITY_UNAVAILABLE", payload=payload,
                duration_ms=(time.perf_counter() - started) * 1000, trace_id=trace_id,
            )
            raise
        except ZabbixAPIError:
            self._best_effort_record(
                principal=principal, capability=str(capability_id), permission=permission,
                decision="error", reason="PROVIDER_ERROR", payload=payload,
                duration_ms=(time.perf_counter() - started) * 1000, trace_id=trace_id,
            )
            raise
        except ConnectorError:
            self._best_effort_record(
                principal=principal, capability=str(capability_id), permission=permission,
                decision="error", reason="CONNECTOR_ERROR", payload=payload,
                duration_ms=(time.perf_counter() - started) * 1000, trace_id=trace_id,
            )
            raise
        except Exception:
            self._best_effort_record(
                principal=principal, capability=str(capability_id), permission=permission,
                decision="error", reason="INTERNAL_ERROR", payload=payload,
                duration_ms=(time.perf_counter() - started) * 1000, trace_id=trace_id,
            )
            raise

    # ------------------------------------------------------------- info tools
    def _handle_server_status(self, payload: dict[str, Any]) -> dict[str, Any]:
        version = self.client.version()
        principal = _CURRENT_PRINCIPAL.get()
        return {
            "connector": {
                "id": CONNECTOR_ID,
                "version": CONNECTOR_VERSION,
                "capability_count": len(CAPABILITIES),
                "api_method_count": len(all_api_methods()),
            },
            "zabbix": {"version": version},
            "principal": ({"name": principal.name, "role": principal.role,
                           "authenticated_by": principal.authenticated_by}
                          if principal else None),
            "config": self.settings.public_summary(),
            "ok": True,
        }

    def _handle_whoami(self, payload: dict[str, Any]) -> dict[str, Any]:
        principal = _CURRENT_PRINCIPAL.get()
        if principal is None:
            raise ConnectorError("authenticated principal is unavailable")
        from .rbac import ROLE_PERMISSIONS

        allowed = [
            spec.id for spec in CAPABILITIES
            if spec.id == _API_CALL or role_has(principal.role, spec.permission)
        ]
        return {
            "name": principal.name,
            "role": principal.role,
            "authenticated_by": principal.authenticated_by,
            "permissions": sorted(ROLE_PERMISSIONS.get(principal.role, frozenset())),
            "allowed_capabilities": sorted(allowed),
        }

    def _handle_policy_describe(self, payload: dict[str, Any]) -> dict[str, Any]:
        return policy_description()

    def _handle_audit_recent(self, payload: dict[str, Any]) -> dict[str, Any]:
        records = self.audit.recent(
            limit=payload.get("limit", 20),
            decision=payload.get("decision"),
            capability=payload.get("capability"),
            principal=payload.get("principal"),
        )
        return {"count": len(records), "records": records}

    def _handle_audit_verify(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.audit.verify()

    def _handle_api_methods(self, payload: dict[str, Any]) -> dict[str, Any]:
        principal = _CURRENT_PRINCIPAL.get()
        role = principal.role if principal else "viewer"
        allowed = allowed_methods_for_role(role)
        query = (payload.get("query") or "").strip().lower()
        if query:
            allowed = [item for item in allowed if query in item["method"].lower()]
        limit = payload.get("limit", 300)
        return {
            "count": min(len(allowed), limit),
            "total": len(all_api_methods()),
            "methods": allowed[:limit],
        }

    def _handle_api_call(self, payload: dict[str, Any]) -> dict[str, Any]:
        result = self.client.call(payload["method"], payload.get("params", {}))
        rendered = json.dumps(result, ensure_ascii=False, default=str)
        if len(rendered) > self.settings.max_result_chars:
            raise ConnectorError("Zabbix result is too large; narrow the query or use a curated tool")
        return {"result": result}

    # --------------------------------------------------------------- wiki tools
    def _handle_wiki_search(self, payload: dict[str, Any]) -> dict[str, Any]:
        results = self.wiki.search(
            payload["query"], payload.get("space", "all"), payload.get("limit", 5)
        )
        return {"query": payload["query"], "space": payload.get("space", "all"),
                "count": len(results), "results": results}

    def _handle_wiki_read(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.wiki.read(payload["path"], payload.get("max_chars", 8000))

    # -------------------------------------------------------- read-only handlers
    def _list(self, method: str, params: dict[str, Any], key: str) -> dict[str, Any]:
        data = self.client.call(method, params)
        if not isinstance(data, list):
            raise ConnectorError(f"Zabbix {method} returned an unexpected non-list result")
        return {"count": len(data), key: data}

    def _handle_host_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "output": ["hostid", "host", "name", "status", "description",
                       "maintenance_status", "maintenance_type", "proxyid"],
            "selectHostGroups": ["groupid", "name"],
            "selectInterfaces": ["interfaceid", "type", "main", "ip", "dns", "port", "available", "error"],
            "selectParentTemplates": ["templateid", "name"],
            "limit": payload.get("limit", 100),
        }
        _copy_ids(params, payload, "hostids", "groupids")
        if "search" in payload:
            params["search"] = {"name": payload["search"], "host": payload["search"]}
            params["searchByAny"] = True
        if "status" in payload:
            params["filter"] = {"status": payload["status"]}
        if "tags" in payload:
            params["tags"] = payload["tags"]
        return self._list("host.get", params, "hosts")

    def _handle_hostgroup_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "output": ["groupid", "name", "flags"],
            "limit": payload.get("limit", 100),
        }
        _copy_ids(params, payload, "groupids")
        if "search" in payload:
            params["search"] = {"name": payload["search"]}
        return self._list("hostgroup.get", params, "hostgroups")

    def _handle_item_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "output": ["itemid", "hostid", "name", "key_", "value_type", "type", "status",
                       "state", "error", "lastvalue", "lastclock", "units", "description"],
            "selectHosts": ["hostid", "host", "name"],
            "limit": payload.get("limit", 100),
        }
        _copy_ids(params, payload, "itemids", "hostids", "groupids")
        if "search" in payload:
            params["search"] = {"name": payload["search"], "key_": payload["search"]}
            params["searchByAny"] = True
        if "key" in payload:
            params.setdefault("filter", {})["key_"] = payload["key"]
        if "value_type" in payload:
            params.setdefault("filter", {})["value_type"] = payload["value_type"]
        return self._list("item.get", params, "items")

    def _handle_history_get(self, payload: dict[str, Any]) -> dict[str, Any]:
        itemids = list(payload["itemids"])
        limit = payload.get("limit", 100)
        if "value_type" in payload:
            grouped: dict[int, list[str]] = {int(payload["value_type"]): itemids}
        else:
            items = self.client.call(
                "item.get", {"output": ["itemid", "value_type"], "itemids": itemids}
            )
            if not isinstance(items, list):
                raise ConnectorError("Zabbix item.get returned an unexpected result")
            discovered: dict[str, int] = {}
            for item in items:
                if isinstance(item, dict) and item.get("itemid") is not None:
                    try:
                        discovered[str(item["itemid"])] = int(item["value_type"])
                    except (KeyError, TypeError, ValueError) as exc:
                        raise ConnectorError("Zabbix item.get returned an invalid value_type") from exc
            missing = [i for i in itemids if i not in discovered]
            if missing:
                raise ConnectorInputError("unknown item id(s): " + ", ".join(missing))
            grouped = {}
            for itemid in itemids:
                grouped.setdefault(discovered[itemid], []).append(itemid)
        rows: list[dict[str, Any]] = []
        for value_type, ids in grouped.items():
            params: dict[str, Any] = {
                "output": _HISTORY_FIELDS,
                "history": value_type,
                "itemids": ids,
                "limit": limit,
            }
            _optional_time(params, payload, "time_from")
            _optional_time(params, payload, "time_to", "time_till")
            data = self.client.call("history.get", params)
            if not isinstance(data, list):
                raise ConnectorError("Zabbix history.get returned an unexpected non-list result")
            rows.extend(data)
        rows.sort(key=lambda row: (int(row.get("clock", 0)) if str(row.get("clock", "")).lstrip("-").isdigit() else 0,
                                   int(row.get("ns", 0)) if str(row.get("ns", "")).isdigit() else 0), reverse=True)
        rows = rows[:limit]
        return {"count": len(rows), "history": rows}

    def _handle_trend_get(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "output": _TREND_FIELDS,
            "itemids": payload["itemids"],
            "limit": payload.get("limit", 500),
        }
        _optional_time(params, payload, "time_from")
        _optional_time(params, payload, "time_to", "time_till")
        return self._list("trend.get", params, "trends")

    def _handle_trigger_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "output": ["triggerid", "description", "expression", "priority", "status",
                       "value", "state", "error", "lastchange", "comments"],
            "selectHosts": ["hostid", "host", "name"],
            "expandDescription": True,
            "limit": payload.get("limit", 100),
        }
        _copy_ids(params, payload, "triggerids", "hostids", "groupids")
        if "search" in payload:
            params["search"] = {"description": payload["search"]}
        if "only_true" in payload:
            params["only_true"] = payload["only_true"]
        if "min_severity" in payload:
            params["min_severity"] = payload["min_severity"]
        return self._list("trigger.get", params, "triggers")

    def _handle_problem_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "output": ["eventid", "source", "object", "objectid", "clock", "ns", "r_eventid",
                       "name", "acknowledged", "severity", "suppressed"],
            "selectTags": "extend",
            "sortfield": "eventid",
            "sortorder": "DESC",
            "limit": payload.get("limit", 100),
        }
        _copy_ids(params, payload, "groupids", "hostids")
        for field in ("severities", "acknowledged", "suppressed", "recent"):
            if field in payload:
                params[field] = payload[field]
        return self._list("problem.get", params, "problems")

    def _handle_event_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "output": ["eventid", "source", "object", "objectid", "clock", "ns", "value",
                       "name", "severity", "acknowledged", "r_eventid", "cause_eventid",
                       "correlationid", "suppressed", "userid", "opdata", "flags"],
            "selectHosts": ["hostid", "name"],
            "limit": payload.get("limit", 100),
        }
        _copy_ids(params, payload, "hostids", "groupids")
        for field in ("severities",):
            if field in payload:
                params[field] = payload[field]
        _optional_time(params, payload, "time_from")
        _optional_time(params, payload, "time_to", "time_till")
        return self._list("event.get", params, "events")

    def _handle_alert_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "output": ["alertid", "alerttype", "clock", "eventid", "mediatypeid", "status",
                       "retries", "error", "esc_step"],
            "limit": payload.get("limit", 100),
        }
        _optional_time(params, payload, "time_from")
        _optional_time(params, payload, "time_to", "time_till")
        return self._list("alert.get", params, "alerts")

    def _handle_template_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "output": ["templateid", "name", "description"],
            "limit": payload.get("limit", 100),
        }
        _copy_ids(params, payload, "templateids")
        if "search" in payload:
            params["search"] = {"name": payload["search"]}
        return self._list("template.get", params, "templates")

    def _handle_maintenance_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "output": ["maintenanceid", "name", "description", "maintenance_type",
                       "active_since", "active_till"],
            "selectHostGroups": ["groupid", "name"],
            "selectTimeperiods": "extend",
            "limit": payload.get("limit", 100),
        }
        _copy_ids(params, payload, "maintenanceids", "groupids", "hostids")
        if "search" in payload:
            params["search"] = {"name": payload["search"]}
        return self._list("maintenance.get", params, "maintenances")

    def _handle_map_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {"output": ["sysmapid", "name", "width", "height"],
                                  "limit": payload.get("limit", 100)}
        if payload.get("mapids") is not None:
            params["sysmapids"] = list(payload["mapids"])
        if "search" in payload:
            params["search"] = {"name": payload["search"]}
        return self._list("map.get", params, "maps")

    def _handle_graph_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {"output": ["graphid", "name", "width", "height"],
                                  "limit": payload.get("limit", 100)}
        _copy_ids(params, payload, "graphids", "hostids")
        if "search" in payload:
            params["search"] = {"name": payload["search"]}
        return self._list("graph.get", params, "graphs")

    def _handle_dashboard_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {"output": ["dashboardid", "name", "userid"],
                                  "limit": payload.get("limit", 100)}
        _copy_ids(params, payload, "dashboardids")
        if "search" in payload:
            params["search"] = {"name": payload["search"]}
        return self._list("dashboard.get", params, "dashboards")

    def _handle_proxy_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "output": ["proxyid", "name", "operating_mode", "state", "description", "version", "lastaccess"],
            "limit": payload.get("limit", 100),
        }
        _copy_ids(params, payload, "proxyids")
        if "search" in payload:
            params["search"] = {"name": payload["search"]}
        return self._list("proxy.get", params, "proxies")

    def _handle_service_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "output": ["serviceid", "name", "status", "algorithm", "sortorder", "weight"],
            "limit": payload.get("limit", 100),
        }
        _copy_ids(params, payload, "serviceids")
        if "search" in payload:
            params["search"] = {"name": payload["search"]}
        return self._list("service.get", params, "services")

    def _handle_sla_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "output": ["slaid", "name", "description", "status"],
            "limit": payload.get("limit", 100),
        }
        _copy_ids(params, payload, "slaids")
        if "search" in payload:
            params["search"] = {"name": payload["search"]}
        return self._list("sla.get", params, "slas")

    def _handle_user_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "output": ["userid", "username", "name", "surname", "roleid", "autologin",
                       "autologout", "lang", "timezone", "url"],
            "selectUsrgrps": ["usrgrpid", "name"],
            "limit": payload.get("limit", 100),
        }
        _copy_ids(params, payload, "userids")
        if "search" in payload:
            params["search"] = {"username": payload["search"], "name": payload["search"],
                                "surname": payload["search"]}
            params["searchByAny"] = True
        return self._list("user.get", params, "users")

    def _handle_auditlog_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "output": ["auditid", "userid", "username", "clock", "ip", "action",
                       "resourcetype", "resourceid", "resourcename", "recordsetid"],
            "limit": payload.get("limit", 100),
        }
        _optional_time(params, payload, "time_from")
        _optional_time(params, payload, "time_to", "time_till")
        return self._list("auditlog.get", params, "auditlogs")

    # --------------------------------------------------------------- actions
    def _handle_event_acknowledge(self, payload: dict[str, Any]) -> dict[str, Any]:
        action = payload.get("action", "acknowledge")
        if action == "add_message" and not payload.get("message"):
            raise ConnectorInputError("message is required when action is add_message")
        bits = _ACK_BITS[action]
        if payload.get("message") is not None:
            bits |= _ACK_BITS["add_message"]
        if payload.get("severity") is not None:
            bits |= 8
        params: dict[str, Any] = {"eventids": payload["eventids"], "action": bits}
        if payload.get("message") is not None:
            params["message"] = payload["message"]
        if payload.get("severity") is not None:
            params["severity"] = payload["severity"]
        result = self.client.call("event.acknowledge", params)
        if isinstance(result, dict):
            return result
        if isinstance(result, list):
            return {"eventids": result}
        raise ConnectorError("Zabbix event.acknowledge returned an unexpected result")

    @staticmethod
    def _maintenance_timeperiods(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], int | None]:
        """Return (timeperiods, duration_seconds or None)."""
        if "duration_seconds" in payload and "timeperiods" in payload:
            raise ConnectorInputError("provide either duration_seconds or timeperiods, not both")
        if "duration_seconds" in payload:
            duration = int(payload["duration_seconds"])
            return [{"period": duration}], duration
        if "timeperiods" in payload:
            periods = payload["timeperiods"]
            if not periods:
                raise ConnectorInputError("timeperiods must not be empty")
            return periods, sum(int(item["period"]) for item in periods)
        return [], None

    @staticmethod
    def _maintenance_targets(payload: dict[str, Any], params: dict[str, Any]) -> None:
        """Translate the friendly id lists to Zabbix 8's groups/hosts/triggers objects."""
        if payload.get("groupids"):
            params["groups"] = [{"groupid": i} for i in payload["groupids"]]
        if payload.get("hostids"):
            params["hosts"] = [{"hostid": i} for i in payload["hostids"]]
        if payload.get("triggerids"):
            params["triggers"] = [{"triggerid": i} for i in payload["triggerids"]]

    def _handle_maintenance_create(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not any(payload.get(field) for field in ("groupids", "hostids", "triggerids")):
            raise ConnectorInputError("at least one of groupids, hostids or triggerids is required")
        periods, duration = self._maintenance_timeperiods(payload)
        active_since = _to_epoch(payload.get("active_since"), "active_since")
        active_till = _to_epoch(payload.get("active_till"), "active_till")
        if active_since is None:
            active_since = int(time.time())
        if active_till is None:
            if duration is None:
                if not periods:
                    duration = 3600
                    periods = [{"period": duration}]
                else:
                    duration = sum(int(item["period"]) for item in periods)
            active_till = active_since + int(duration)
        if not periods:
            periods = [{"period": max(active_till - active_since, 1)}]
        params: dict[str, Any] = {
            "name": payload["name"],
            "maintenance_type": payload.get("maintenance_type", 0),
            "active_since": active_since,
            "active_till": active_till,
            "timeperiods": periods,
        }
        for field in ("description", "tags", "tags_evaltype"):
            if field in payload:
                params[field] = payload[field]
        self._maintenance_targets(payload, params)
        result = self.client.call("maintenance.create", params)
        if isinstance(result, dict):
            return result
        if isinstance(result, list):
            return {"maintenanceids": result}
        raise ConnectorError("Zabbix maintenance.create returned an unexpected result")

    def _handle_maintenance_update(self, payload: dict[str, Any]) -> dict[str, Any]:
        if set(payload) <= {"maintenanceid"}:
            raise ConnectorInputError("maintenance.update needs at least one field besides maintenanceid")
        params: dict[str, Any] = {"maintenanceid": payload["maintenanceid"]}
        for field in ("name", "description", "maintenance_type", "tags", "tags_evaltype"):
            if field in payload:
                params[field] = payload[field]
        self._maintenance_targets(payload, params)
        active_since = _to_epoch(payload.get("active_since"), "active_since")
        active_till = _to_epoch(payload.get("active_till"), "active_till")
        if active_since is not None:
            params["active_since"] = active_since
        if active_till is not None:
            params["active_till"] = active_till
        if "duration_seconds" in payload or "timeperiods" in payload:
            periods, duration = self._maintenance_timeperiods(payload)
            if periods:
                params["timeperiods"] = periods
            if duration is not None and active_till is None:
                if active_since is None:
                    existing = self.client.call(
                        "maintenance.get",
                        {"output": ["maintenanceid", "active_since"],
                         "maintenanceids": [payload["maintenanceid"]]},
                    )
                    if not isinstance(existing, list) or not existing:
                        raise ConnectorInputError("maintenanceid was not found")
                    active_since = _to_epoch(existing[0].get("active_since"), "active_since")
                    if active_since is None:
                        raise ConnectorError("Zabbix maintenance.get returned no active_since")
                params["active_till"] = active_since + duration
        result = self.client.call("maintenance.update", params)
        if isinstance(result, dict):
            return result
        return {"maintenanceids": result}

    def _handle_maintenance_delete(self, payload: dict[str, Any]) -> dict[str, Any]:
        result = self.client.call("maintenance.delete", {"maintenanceids": payload["maintenanceids"]})
        if isinstance(result, dict):
            return result
        return {"maintenanceids": result}

