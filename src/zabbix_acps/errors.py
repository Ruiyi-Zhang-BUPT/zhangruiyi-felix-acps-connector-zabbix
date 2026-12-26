"""Public error hierarchy.

The ACPs-R runtime treats exceptions as fail-closed outcomes.  Error messages
never contain credentials; callers can rely on stable class names and the
``reason_code`` attribute on authorization and authentication failures.
"""

from __future__ import annotations


class ConnectorError(RuntimeError):
    """Base class for a failed connector operation."""


class ConnectorInputError(ConnectorError, ValueError):
    """The capability id, payload, or a parameter violates the contract."""


class ConnectorUnavailableError(ConnectorError):
    """Required configuration or a credential is missing."""

    code = "CAPABILITY_UNAVAILABLE"

    def __init__(self, message: str) -> None:
        super().__init__(f"CAPABILITY_UNAVAILABLE: {message}")


class AuthenticationError(ConnectorError):
    """The caller could not be authenticated."""

    def __init__(self, message: str, *, reason_code: str = "AUTHENTICATION_FAILED") -> None:
        self.reason_code = reason_code
        super().__init__(message)


class AuthorizationError(ConnectorError):
    """The authenticated principal lacks the permission for this call."""

    def __init__(self, message: str, *, reason_code: str = "PERMISSION_DENIED") -> None:
        self.reason_code = reason_code
        super().__init__(message)


class ZabbixAPIError(ConnectorError):
    """Zabbix answered with a JSON-RPC error object."""

    def __init__(self, method: str, code: int | str, message: str, data: str | None = None) -> None:
        self.method = method
        self.code = code
        self.provider_message = message
        self.data = data
        detail = f"{method}: Zabbix API error {code}: {message}"
        if data:
            detail += f" ({data})"
        super().__init__(detail)


class ZabbixTransportError(ConnectorError):
    """The Zabbix endpoint could not be reached or returned an invalid response."""
