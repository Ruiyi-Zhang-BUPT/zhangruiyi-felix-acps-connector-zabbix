"""Deny-by-default RBAC and API method permission classification."""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources
from typing import Any

from .errors import ConnectorInputError

# Permission atoms.  These intentionally describe what the caller may do,
# not which Zabbix user they are.
COMMON_READ = frozenset(
    {"status.read", "wiki.read", "policy.read", "api.read", "monitor.read"}
)
ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "viewer": COMMON_READ,
    "responder": COMMON_READ | {"incident.respond"},
    "operator": COMMON_READ | {"incident.respond", "monitor.write"},
    "administrator": COMMON_READ
    | {"incident.respond", "monitor.write", "admin.read", "admin.write", "audit.read"},
}
ROLE_DESCRIPTIONS: dict[str, str] = {
    "viewer": "Read monitoring data, discovery, wiki and status only.",
    "responder": "Viewer plus event acknowledgement and messages.",
    "operator": "Responder plus maintenance and non-administrative configuration writes.",
    "administrator": "All permissions, including account, settings and connector audit access.",
}

# Methods the connector never allows through the generic API capability.  These
# would either confuse the connector's own outbound session or expose an
# authentication bootstrap path that belongs outside the capability surface.
BLOCKED_METHODS = frozenset(
    {"user.login", "user.logout", "user.checkauthentication"}
)

# Objects whose data is administrative / sensitive even for read methods.
_ADMIN_OBJECTS = frozenset(
    {
        "user",
        "usergroup",
        "role",
        "token",
        "authentication",
        "autoregistration",
        "userdirectory",
        "mfa",
        "settings",
        "module",
        "connector",
        "housekeeping",
        "configuration",
        "auditlog",
        "script",
        "task",
        "serverinfo",
        "alert",
        "usermacro",
        "mediatype",
        "proxy",
        "httptest",
        "action",
        "correlation",
        "discoveryrule",
        "discoveryruleprototype",
        "drule",
        "report",
    }
)

# Objects whose write methods are within an operator's trusted monitoring
# configuration remit.  Anything not listed (e.g. remote-command actions,
# notification media, scripts, global macros, proxies, discovery, history
# clearing) is administrator-only on the write side.
_MONITOR_WRITE_OBJECTS = frozenset(
    {
        "host",
        "hostgroup",
        "hostinterface",
        "hostprototype",
        "item",
        "itemprototype",
        "trigger",
        "triggerprototype",
        "graph",
        "graphprototype",
        "maintenance",
        "map",
        "dashboard",
        "templatedashboard",
        "template",
        "templategroup",
        "service",
        "sla",
        "iconmap",
        "image",
        "regexp",
        "valuemap",
    }
)
# Read-like verbs that do not end in .get.
_READ_METHODS = frozenset(
    {
        "apiinfo.version",
        "configuration.export",
        "configuration.importcompare",
        "dashboard.widget_fields",
        "script.getscriptsbyevents",
        "script.getscriptsbyhosts",
        "sla.getsli",
        "user.checkauthentication",
    }
)


def role_has(role: str, permission: str) -> bool:
    """Return True only when the role explicitly grants the permission."""
    return permission in ROLE_PERMISSIONS.get(role, frozenset())


def is_blocked_method(method: str) -> bool:
    return method in BLOCKED_METHODS


@lru_cache(maxsize=1)
def api_method_catalog() -> dict[str, Any]:
    """Load the pinned Zabbix 8.0 API method catalog."""
    resource = resources.files("zabbix_acps").joinpath("data/api_methods_8.0.json")
    return json.loads(resource.read_text(encoding="utf-8"))


def all_api_methods() -> tuple[str, ...]:
    return tuple(api_method_catalog()["methods"])


def is_known_api_method(method: str) -> bool:
    return method in api_method_catalog()["methods"]


def permission_for_method(method: str) -> str:
    """Classify a known Zabbix API method into a permission atom.

    Unknown methods fail closed with ConnectorInputError before any network
    request.  Blocked authentication-control methods raise the same error.
    """
    if not isinstance(method, str) or not method.strip():
        raise ConnectorInputError("method must be a non-empty string")
    method = method.strip()
    if not is_known_api_method(method):
        raise ConnectorInputError(f"unknown Zabbix API method: {method!r}")
    if method in BLOCKED_METHODS:
        raise ConnectorInputError(
            f"Zabbix API method {method!r} is blocked through the connector"
        )
    obj = method.split(".", 1)[0]
    action = method.split(".", 1)[1]
    is_read = (
        method in _READ_METHODS
        or action == "get"
        or action.endswith("get")
        or action in {"getsli", "getscriptsbyevents", "getscriptsbyhosts", "widget_fields", "export", "importcompare"}
    )
    if is_read:
        if obj in _ADMIN_OBJECTS:
            return "admin.read"
        return "monitor.read"
    if method == "event.acknowledge":
        return "incident.respond"
    if obj in _MONITOR_WRITE_OBJECTS:
        return "monitor.write"
    return "admin.write"


def allowed_methods_for_role(role: str) -> list[dict[str, str]]:
    """Return the known, non-blocked methods this role may call, sorted."""
    allowed: list[dict[str, str]] = []
    for method in all_api_methods():
        if is_blocked_method(method):
            continue
        permission = permission_for_method(method)
        if role_has(role, permission):
            allowed.append({"method": method, "permission": permission})
    return allowed


def policy_description() -> dict[str, Any]:
    """A secret-free description of roles and permissions for discovery."""
    return {
        "roles": {
            role: {
                "description": ROLE_DESCRIPTIONS[role],
                "permissions": sorted(ROLE_PERMISSIONS[role]),
            }
            for role in ("viewer", "responder", "operator", "administrator")
        },
        "api_method_count": len(all_api_methods()),
        "blocked_methods": sorted(BLOCKED_METHODS),
    }
