"""ACPs-R connector entrypoint.

Importing this module is cheap.  Settings and the service are constructed on
first invoke from the process environment, so an ACPs-R runtime (or tests) can
set the environment before calls.
"""

from __future__ import annotations

import threading
from typing import Any

from .catalog import capabilities as _catalog_capabilities
from .service import ZabbixService
from .settings import Settings

_SERVICE_LOCK = threading.Lock()
_SERVICES: dict[Settings, ZabbixService] = {}


def get_service() -> ZabbixService:
    """Return the cached service for the current environment settings."""
    settings = Settings.from_env()
    with _SERVICE_LOCK:
        service = _SERVICES.get(settings)
        if service is None:
            service = ZabbixService(settings)
            _SERVICES[settings] = service
        return service


class ZabbixACPConnector:
    """The object named by acps-connector.json: zabbix_acps.connector:CONNECTOR."""

    def capabilities(self) -> list[dict[str, Any]]:
        return _catalog_capabilities()

    def invoke(self, capability_id: str, payload: Any) -> dict[str, Any]:
        return get_service().invoke(capability_id, payload)


CONNECTOR = ZabbixACPConnector()
