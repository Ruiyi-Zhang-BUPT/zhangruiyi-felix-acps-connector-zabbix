"""Capability catalog: the single source for the manifest and runtime routing."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

CONNECTOR_ID = "zabbix.acps"
CONNECTOR_VERSION = "0.1.0"
CONNECTOR_SCHEMA = "acps-r-connector/v0.2"
CONNECTOR_API_VERSION = "acps-r-connector-api/v0.2"
CONNECTOR_ENTRYPOINT = "zabbix_acps.connector:CONNECTOR"
PROVIDER_AIC = "1.2.156.3088.1.1.34C2.478BDF.3GF546.0JU4"
RETENTION_DAYS = 30

PURPOSE_READ = ["monitoring.read", "monitoring.triage"]
PURPOSE_DIAG = ["monitoring.read", "monitoring.diagnostics"]
PURPOSE_ADMIN = ["monitoring.admin", "security.audit"]
PURPOSE_ACK = ["incident.response", "monitoring.triage"]
PURPOSE_WRITE = ["monitoring.configuration", "monitoring.automation"]
PURPOSE_META = ["agent.governance", "tool.testing"]
PURPOSE_WIKI = ["agent.guidance", "tool.discovery"]
PURPOSE_API = [
    "monitoring.read",
    "monitoring.triage",
    "monitoring.diagnostics",
    "monitoring.administration",
    "monitoring.automation",
    "monitoring.configuration",
    "monitoring.admin",
    "security.audit",
    "incident.response",
    "agent.governance",
    "tool.testing",
]


def _ids(description: str, *, max_items: int = 1000) -> dict[str, Any]:
    return {
        "type": "array",
        "items": {"type": "string", "pattern": "^[0-9]{1,20}$"},
        "maxItems": max_items,
        "description": description,
    }


def _limit(default: int = 100, maximum: int = 500, description: str | None = None) -> dict[str, Any]:
    return {
        "type": "integer",
        "minimum": 1,
        "maximum": maximum,
        "default": default,
        "description": description or f"最多返回条数（1-{maximum}，默认 {default}）",
    }


def _str(description: str, *, max_length: int = 128, min_length: int = 1) -> dict[str, Any]:
    return {"type": "string", "minLength": min_length, "maxLength": max_length, "description": description}


def _time(description: str) -> dict[str, Any]:
    return {
        "type": ["string", "integer"],
        "description": description + "（Unix 秒或 ISO 8601，如 2026-12-27T00:00:00+08:00）",
    }


def _schema(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    obj: dict[str, Any] = {
        "type": "object",
        "properties": properties,
        "additionalProperties": False,
    }
    if required:
        obj["required"] = required
    return obj


_TAGS_SCHEMA = {
    "type": "array",
    "maxItems": 50,
    "items": {
        "type": "object",
        "properties": {
            "tag": _str("Tag name", max_length=128),
            "value": _str("Tag value", max_length=255, min_length=0),
            "operator": {"type": "integer", "minimum": 0, "maximum": 3},
        },
        "required": ["tag"],
        "additionalProperties": False,
    },
    "description": "Zabbix tag filter 或要附加的 tags。",
}

_TIMEPERIOD_SCHEMA = {
    "type": "array",
    "maxItems": 50,
    "description": "Zabbix maintenance timeperiod 对象列表；period 单位为秒。",
    "items": {
        "type": "object",
        "properties": {
            "period": {"type": "integer", "minimum": 300, "maximum": 31536000, "description": "持续秒数（Zabbix 最小 300）"},
            "timeperiod_type": {"type": "integer", "minimum": 0, "maximum": 3},
            "start_time": {"type": "integer", "minimum": 0},
            "every": {"type": "integer", "minimum": 1},
            "day_of_month": {"type": "integer", "minimum": 1, "maximum": 31},
            "day_of_week": {"type": "integer", "minimum": 1, "maximum": 7},
            "month": {"type": "integer", "minimum": 1, "maximum": 12},
        },
        "required": ["period"],
        "additionalProperties": False,
    },
}


@dataclass(frozen=True)
class CapabilitySpec:
    suffix: str
    title: str
    description: str
    input_schema: dict[str, Any]
    allowed_purposes: tuple[str, ...]
    max_data_class: str
    permission: str
    mcp_name: str
    allow_raw_sensitive: bool = False
    retention_days: int = RETENTION_DAYS

    @property
    def id(self) -> str:
        return f"{CONNECTOR_ID}.{self.suffix}"

    def manifest_entry(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "input_schema": copy.deepcopy(self.input_schema),
            "allowed_purposes": list(self.allowed_purposes),
            "max_data_class": self.max_data_class,
            "allow_raw_sensitive": self.allow_raw_sensitive,
            "retention_days": self.retention_days,
        }


def _spec(
    suffix: str,
    title: str,
    description: str,
    input_schema: dict[str, Any],
    permission: str,
    purposes: list[str],
    *,
    max_data_class: str = "internal",
    mcp_name: str | None = None,
) -> CapabilitySpec:
    return CapabilitySpec(
        suffix=suffix,
        title=title,
        description=description,
        input_schema=input_schema,
        allowed_purposes=tuple(purposes),
        max_data_class=max_data_class,
        permission=permission,
        mcp_name=mcp_name or ("zabbix_acps_" + suffix.replace(".", "_")),
    )


def _build_specs() -> list[CapabilitySpec]:
    specs: list[CapabilitySpec] = []

    # --- Governance / discovery ------------------------------------------------
    specs.append(_spec(
        "server.status", "Zabbix connector status",
        "查看 connector 版本、当前 principal/role、Zabbix 版本与连接状态。不会返回任何凭据。",
        _schema({}), "status.read", PURPOSE_META,
    ))
    specs.append(_spec(
        "whoami", "Current principal and permissions",
        "返回已认证 principal 的名称、角色与权限集合（RBAC），用于调用前自检。",
        _schema({}), "status.read", PURPOSE_META,
    ))
    specs.append(_spec(
        "policy.describe", "Describe RBAC policy",
        "列出 connector 的四种角色及其 permission 集合、API 方法总数与永远阻断的方法。",
        _schema({}), "policy.read", PURPOSE_META,
    ))
    specs.append(_spec(
        "audit.recent", "Recent connector audit records",
        "读取本 connector 的审计链记录（仅管理员）。可筛选 decision/capability/principal；不返回原始 payload。",
        _schema({
            "limit": _limit(20, 100),
            "decision": {"type": "string", "enum": ["allow", "deny", "error"]},
            "capability": _str("按 capability id 精确过滤", max_length=100),
            "principal": _str("按 principal 名精确过滤", max_length=80),
        }), "audit.read", PURPOSE_ADMIN,
    ))
    specs.append(_spec(
        "audit.verify", "Verify connector audit chain",
        "校验审计 JSONL 的序号、prev_hash 与每条记录的 SHA-256；发现篡改/断链时返回 ok=false 与 first_bad_seq。",
        _schema({}), "audit.read", PURPOSE_ADMIN,
    ))
    specs.append(_spec(
        "api.methods", "List allowed Zabbix API methods",
        "列出当前角色在当前 Zabbix 8.0 方法目录内获准调用的 API 方法及 permission 类别。可按方法名子串过滤；total 始终是目录总数 232。",
        _schema({
            "query": _str("方法名子串或前缀（不区分大小写，可留空）", max_length=80, min_length=0),
            "limit": _limit(300, 300),
        }), "api.read", ["tool.discovery", "agent.governance"], max_data_class="public",
    ))
    specs.append(_spec(
        "api.call", "Call a Zabbix API method",
        "调用经过 pinned 8.0 方法目录校验的 Zabbix JSON-RPC 方法，并执行 RBAC、审计。未知/阻断方法在任何网络请求前拒绝。",
        _schema({
            "method": {"type": "string", "pattern": "^[a-z0-9_]+\\.[a-z0-9_]+$", "description": "Zabbix API 方法名，如 host.get"},
            "params": {"type": ["object", "array"], "description": "传递给 Zabbix API 的参数对象或数组"},
        }, ["method"]), "dynamic", PURPOSE_API, max_data_class="important_core",
    ))
    specs.append(_spec(
        "wiki.search", "Search the Zabbix connector wiki",
        "搜索随 connector 打包的技术 Wiki（tech）与用户 Wiki（user）；返回 path、space、title、snippet、score。",
        _schema({
            "query": _str("搜索关键词", max_length=200),
            "space": {"type": "string", "enum": ["all", "tech", "user"], "default": "all"},
            "limit": _limit(5, 20),
        }, ["query"]), "wiki.read", PURPOSE_WIKI, max_data_class="public",
    ))
    specs.append(_spec(
        "wiki.read", "Read a wiki page",
        "读取 user 或 tech Wiki 中的一篇 Markdown。path 必须来自 wiki.search 返回的 path，不接受路径遍历。",
        _schema({
            "path": _str("Wiki 相对路径，如 user/maintenance.md", max_length=200),
            "max_chars": {"type": "integer", "minimum": 200, "maximum": 20000, "default": 8000},
        }, ["path"]), "wiki.read", PURPOSE_WIKI, max_data_class="public",
    ))

    # --- Curated monitoring reads ---------------------------------------------
    specs.append(_spec(
        "host.list", "List Zabbix hosts",
        "列出主机（host.get），可按 hostid/hostgroupid/名称搜索/启用状态过滤。默认返回 100 条，最多 500。",
        _schema({
            "hostids": _ids("主机 ID 列表"),
            "groupids": _ids("主机组 ID 列表"),
            "search": _str("按可见名或技术名模糊搜索", max_length=128),
            "status": {"type": "integer", "enum": [0, 1], "description": "0 受监控，1 未受监控"},
            "tags": _TAGS_SCHEMA,
            "limit": _limit(),
        }), "monitor.read", PURPOSE_READ,
    ))
    specs.append(_spec(
        "hostgroup.list", "List Zabbix host groups",
        "列出主机组（hostgroup.get），可按 ID 或名称搜索。",
        _schema({
            "groupids": _ids("主机组 ID 列表"),
            "search": _str("按主机组名称模糊搜索", max_length=128),
            "limit": _limit(),
        }), "monitor.read", PURPOSE_READ,
    ))
    specs.append(_spec(
        "item.list", "List Zabbix items",
        "列出监控项（item.get），可按 hostid/itemid/value_type 过滤并模糊搜索名称或 key。",
        _schema({
            "itemids": _ids("监控项 ID 列表"),
            "hostids": _ids("主机 ID 列表"),
            "groupids": _ids("主机组 ID 列表"),
            "search": _str("按名称或 key 模糊搜索", max_length=128),
            "key": _str("监控项 key 精确过滤", max_length=255),
            "value_type": {"type": "integer", "enum": [0, 1, 2, 3, 4, 5, 6], "description": "Zabbix value_type"},
            "limit": _limit(),
        }), "monitor.read", PURPOSE_READ,
    ))
    specs.append(_spec(
        "history.get", "Get item history",
        "读取一个或多个监控项的历史值（history.get）。未给 value_type 时先查 item.get 以取得类型；混合类型会分组查询。",
        _schema({
            "itemids": _ids("监控项 ID 列表", max_items=100),
            "value_type": {"type": "integer", "enum": [0, 1, 2, 3, 4, 5, 6], "description": "可选；不提供时自动查询"},
            "time_from": _time("起始时间"),
            "time_to": _time("结束时间"),
            "limit": _limit(100, 5000),
        }, ["itemids"]), "monitor.read", PURPOSE_DIAG, max_data_class="sensitive_personal",
    ))
    specs.append(_spec(
        "trend.get", "Get item trends",
        "读取数值监控项的聚合趋势（trend.get），含 min/avg/max。",
        _schema({
            "itemids": _ids("监控项 ID 列表", max_items=100),
            "time_from": _time("起始时间"),
            "time_to": _time("结束时间"),
            "limit": _limit(500, 5000),
        }, ["itemids"]), "monitor.read", PURPOSE_DIAG,
    ))
    specs.append(_spec(
        "trigger.list", "List Zabbix triggers",
        "列出触发器（trigger.get），可按主机/主机组、名称、是否处于 PROBLEM 状态及最低严重级别过滤。",
        _schema({
            "triggerids": _ids("触发器 ID 列表"),
            "hostids": _ids("主机 ID 列表"),
            "groupids": _ids("主机组 ID 列表"),
            "search": _str("按触发器描述模糊搜索", max_length=128),
            "only_true": {"type": "boolean", "description": "仅返回当前处于 PROBLEM 的触发器"},
            "min_severity": {"type": "integer", "minimum": 0, "maximum": 5},
            "limit": _limit(),
        }), "monitor.read", PURPOSE_READ,
    ))
    specs.append(_spec(
        "problem.list", "List current Zabbix problems",
        "列出当前问题（problem.get），可按主机/组、严重级别、确认状态、抑制状态过滤。",
        _schema({
            "groupids": _ids("主机组 ID 列表"),
            "hostids": _ids("主机 ID 列表"),
            "severities": {"type": "array", "maxItems": 6, "items": {"type": "integer", "minimum": 0, "maximum": 5}, "uniqueItems": True},
            "acknowledged": {"type": "boolean"},
            "suppressed": {"type": "boolean"},
            "recent": {"type": "boolean"},
            "limit": _limit(),
        }), "monitor.read", PURPOSE_READ,
    ))
    specs.append(_spec(
        "event.list", "List Zabbix events",
        "按时间范围、主机/组与严重级别列出事件（event.get），含问题发生与恢复事件。",
        _schema({
            "hostids": _ids("主机 ID 列表"),
            "groupids": _ids("主机组 ID 列表"),
            "severities": {"type": "array", "maxItems": 6, "items": {"type": "integer", "minimum": 0, "maximum": 5}, "uniqueItems": True},
            "time_from": _time("起始时间"),
            "time_to": _time("结束时间"),
            "limit": _limit(),
        }), "monitor.read", PURPOSE_READ,
    ))
    specs.append(_spec(
        "alert.list", "List Zabbix alerts",
        "列出告警投递记录（alert.get），默认不返回收件人地址/正文等敏感字段。",
        _schema({
            "time_from": _time("起始时间"),
            "time_to": _time("结束时间"),
            "limit": _limit(),
        }), "monitor.read", PURPOSE_READ,
    ))
    specs.append(_spec(
        "template.list", "List Zabbix templates",
        "列出模板（template.get），可按 ID 或名称搜索。",
        _schema({
            "templateids": _ids("模板 ID 列表"),
            "search": _str("按模板名称模糊搜索", max_length=128),
            "limit": _limit(),
        }), "monitor.read", PURPOSE_READ,
    ))
    specs.append(_spec(
        "maintenance.list", "List maintenance windows",
        "列出维护窗口（maintenance.get），可按 ID、主机/组、名称过滤。",
        _schema({
            "maintenanceids": _ids("维护窗口 ID 列表"),
            "groupids": _ids("主机组 ID 列表"),
            "hostids": _ids("主机 ID 列表"),
            "search": _str("按维护名称模糊搜索", max_length=128),
            "limit": _limit(),
        }), "monitor.read", PURPOSE_READ,
    ))
    specs.append(_spec(
        "map.list", "List Zabbix network maps",
        "列出拓扑图（map.get），可按 ID 或名称搜索。",
        _schema({
            "mapids": _ids("拓扑图 ID 列表"),
            "search": _str("按拓扑图名称模糊搜索", max_length=128),
            "limit": _limit(),
        }), "monitor.read", PURPOSE_READ,
    ))
    specs.append(_spec(
        "graph.list", "List Zabbix graphs",
        "列出图表定义（graph.get），可按主机、ID 或名称过滤。",
        _schema({
            "graphids": _ids("图表 ID 列表"),
            "hostids": _ids("主机 ID 列表"),
            "search": _str("按图表名称模糊搜索", max_length=128),
            "limit": _limit(),
        }), "monitor.read", PURPOSE_READ,
    ))
    specs.append(_spec(
        "dashboard.list", "List Zabbix dashboards",
        "列出仪表板（dashboard.get），可按 ID 或名称搜索。",
        _schema({
            "dashboardids": _ids("仪表板 ID 列表"),
            "search": _str("按仪表板名称模糊搜索", max_length=128),
            "limit": _limit(),
        }), "monitor.read", PURPOSE_READ,
    ))
    specs.append(_spec(
        "proxy.list", "List Zabbix proxies",
        "列出 proxy（proxy.get）及其状态与版本。",
        _schema({
            "proxyids": _ids("Proxy ID 列表"),
            "search": _str("按 proxy 名称模糊搜索", max_length=128),
            "limit": _limit(),
        }), "monitor.read", PURPOSE_READ,
    ))
    specs.append(_spec(
        "service.list", "List Zabbix business services",
        "列出业务服务（service.get）的 ID、名称与状态。",
        _schema({
            "serviceids": _ids("业务服务 ID 列表"),
            "search": _str("按业务服务名称模糊搜索", max_length=128),
            "limit": _limit(),
        }), "monitor.read", PURPOSE_READ,
    ))
    specs.append(_spec(
        "sla.list", "List Zabbix SLAs",
        "列出 SLA 定义（sla.get）的 ID、名称、状态与描述。",
        _schema({
            "slaids": _ids("SLA ID 列表"),
            "search": _str("按 SLA 名称模糊搜索", max_length=128),
            "limit": _limit(),
        }), "monitor.read", PURPOSE_READ,
    ))
    specs.append(_spec(
        "user.list", "List Zabbix users (admin)",
        "列出 Zabbix 用户（user.get）的账号资料、角色和用户组；需要 administrator 角色（admin.read）。",
        _schema({
            "userids": _ids("用户 ID 列表"),
            "search": _str("按用户名/姓名模糊搜索", max_length=128),
            "limit": _limit(),
        }), "admin.read", PURPOSE_ADMIN, max_data_class="sensitive_personal",
    ))
    specs.append(_spec(
        "auditlog.list", "List Zabbix audit log entries (admin)",
        "读取 Zabbix 自身审计日志（auditlog.get）的元数据；不返回 details 字段。需要 administrator 角色（admin.read）。",
        _schema({
            "time_from": _time("起始时间"),
            "time_to": _time("结束时间"),
            "limit": _limit(),
        }), "admin.read", PURPOSE_ADMIN, max_data_class="sensitive_personal",
    ))

    # --- Typed actions ---------------------------------------------------------
    specs.append(_spec(
        "event.acknowledge", "Acknowledge or close Zabbix events",
        "对事件执行 acknowledge/unacknowledge/close/add_message（event.acknowledge）。message 自动合并 add-message 位；需要 incident.respond。",
        _schema({
            "eventids": _ids("事件 ID 列表", max_items=100),
            "action": {"type": "string", "enum": ["acknowledge", "unacknowledge", "close", "add_message"], "default": "acknowledge"},
            "message": _str("确认消息；action=add_message 时必填", max_length=2048),
            "severity": {"type": "integer", "minimum": 0, "maximum": 5, "description": "可选，仅与 acknowledge/change severity 场景搭配"},
        }, ["eventids"]), "incident.respond", PURPOSE_ACK,
    ))
    specs.append(_spec(
        "maintenance.create", "Create a maintenance window",
        "创建维护窗口（maintenance.create）。至少提供一个 groupids/hostids/triggerids；可用 duration_seconds 简化 timeperiods。需要 monitor.write。",
        _schema({
            "name": _str("维护窗口名称", max_length=128),
            "description": _str("说明", max_length=1024, min_length=0),
            "groupids": _ids("主机组 ID 列表"),
            "hostids": _ids("主机 ID 列表"),
            "triggerids": _ids("触发器 ID 列表"),
            "active_since": _time("开始时间；缺省为当前时间"),
            "active_till": _time("结束时间；缺省为 active_since + duration"),
            "duration_seconds": {"type": "integer", "minimum": 300, "maximum": 31536000, "description": "简写：单个连续 timeperiod 与 active_till"},
            "maintenance_type": {"type": "integer", "enum": [0, 1], "default": 0},
            "timeperiods": _TIMEPERIOD_SCHEMA,
            "tags": _TAGS_SCHEMA,
            "tags_evaltype": {"type": "integer", "enum": [0, 1], "description": "Zabbix 8.0 tag 评估方式"},
        }, ["name"]), "monitor.write", PURPOSE_WRITE,
    ))
    specs.append(_spec(
        "maintenance.update", "Update a maintenance window",
        "更新维护窗口（maintenance.update）；必须给 maintenanceid 以及至少一个待更新字段。需要 monitor.write。",
        _schema({
            "maintenanceid": {"type": "string", "pattern": "^[0-9]{1,20}$"},
            "name": _str("维护窗口名称", max_length=128),
            "description": _str("说明", max_length=1024, min_length=0),
            "groupids": _ids("主机组 ID 列表"),
            "hostids": _ids("主机 ID 列表"),
            "triggerids": _ids("触发器 ID 列表"),
            "active_since": _time("开始时间"),
            "active_till": _time("结束时间"),
            "duration_seconds": {"type": "integer", "minimum": 300, "maximum": 31536000, "description": "从当前窗口 active_since（缺省查 maintenance.get）起算；若窗口已过期请显式给 active_since"},
            "maintenance_type": {"type": "integer", "enum": [0, 1]},
            "timeperiods": _TIMEPERIOD_SCHEMA,
            "tags": _TAGS_SCHEMA,
            "tags_evaltype": {"type": "integer", "enum": [0, 1]},
        }, ["maintenanceid"]), "monitor.write", PURPOSE_WRITE,
    ))
    specs.append(_spec(
        "maintenance.delete", "Delete maintenance windows",
        "按 maintenanceid 列表删除维护窗口（maintenance.delete）。需要 monitor.write。",
        _schema({
            "maintenanceids": _ids("维护窗口 ID 列表", max_items=100),
        }, ["maintenanceids"]), "monitor.write", PURPOSE_WRITE,
    ))
    return specs


CAPABILITIES: tuple[CapabilitySpec, ...] = tuple(_build_specs())
CAPABILITY_BY_ID: dict[str, CapabilitySpec] = {spec.id: spec for spec in CAPABILITIES}
CAPABILITY_BY_MCP_NAME: dict[str, CapabilitySpec] = {spec.mcp_name: spec for spec in CAPABILITIES}


def build_manifest() -> dict[str, Any]:
    """Return the exact JSON document committed as acps-connector.json."""
    return {
        "schema": CONNECTOR_SCHEMA,
        "api_version": CONNECTOR_API_VERSION,
        "connector_id": CONNECTOR_ID,
        "version": CONNECTOR_VERSION,
        "entrypoint": CONNECTOR_ENTRYPOINT,
        "provider_aic": PROVIDER_AIC,
        "capabilities": [spec.manifest_entry() for spec in CAPABILITIES],
    }


def capabilities() -> list[dict[str, Any]]:
    """Fresh deep copy of the manifest capabilities for the connector object."""
    return [copy.deepcopy(spec.manifest_entry()) for spec in CAPABILITIES]
