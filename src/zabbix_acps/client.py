"""A small, defensive Zabbix JSON-RPC client using only the standard library."""

from __future__ import annotations

import json
import ssl
import threading
import urllib.error
import urllib.request
from typing import Any

from .errors import ConnectorError, ZabbixAPIError, ZabbixTransportError
from .settings import Settings

USER_AGENT = "zabbix-acps-connector/0.1.0"
_MAX_ERROR_TEXT = 400


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never replay credentials to a redirect target."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


def _parse_rpc_body(raw: bytes) -> dict[str, Any]:
    if not isinstance(raw, (bytes, bytearray)):
        raise ZabbixTransportError("Zabbix response body is not bytes")
    try:
        payload = json.loads(bytes(raw).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ZabbixTransportError("Zabbix returned a non-JSON response") from exc
    if not isinstance(payload, dict):
        raise ZabbixTransportError("Zabbix returned a non-object JSON-RPC response")
    return payload


def _validate_rpc_response(payload: dict[str, Any], expected_id: int) -> Any:
    if payload.get("jsonrpc") != "2.0":
        raise ZabbixTransportError("Zabbix returned an invalid JSON-RPC version")
    if payload.get("id") != expected_id:
        raise ZabbixTransportError("Zabbix returned a mismatched JSON-RPC id")
    if "result" not in payload:
        raise ZabbixTransportError("Zabbix response has no result")
    return payload["result"]


class ZabbixClient:
    """JSON-RPC client for one configured Zabbix API endpoint.

    Error messages are sanitised against configured secrets.  This client is
    thread-safe: the request id and login session are guarded by an RLock.
    """

    def __init__(self, settings: Settings) -> None:
        self.api_url = settings.api_url
        self.timeout = settings.timeout_seconds
        self.max_response_bytes = settings.max_response_bytes
        self._api_token = settings.api_token
        self._username = settings.username
        self._password = settings.password
        self._session_token: str | None = None
        self._id = 0
        self._lock = threading.RLock()
        context: ssl.SSLContext
        if settings.verify_tls:
            context = ssl.create_default_context(cafile=settings.ca_bundle)
        else:
            context = ssl._create_unverified_context()  # noqa: SLF001 - explicit opt-out only
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=context),
            _NoRedirect(),
        )

    def _redact(self, text: str) -> str:
        for secret in (self._api_token, self._password, self._session_token):
            if secret:
                text = text.replace(secret, "[redacted]")
        return text

    def _send(self, method: str, params: Any, authorization: str | None) -> Any:
        with self._lock:
            self._id += 1
            request_id = self._id
        body = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params if params is not None else {},
            "id": request_id,
        }
        headers = {
            "Content-Type": "application/json-rpc",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        if authorization:
            headers["Authorization"] = authorization
        request = urllib.request.Request(
            self.api_url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                raw = response.read(self.max_response_bytes + 1)
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read(_MAX_ERROR_TEXT).decode("utf-8", "replace").strip()
            except Exception:  # noqa: BLE001 - error detail is best effort
                pass
            message = f"Zabbix HTTP error {exc.code} for {method}"
            if detail:
                message += f": {self._redact(detail[:_MAX_ERROR_TEXT])}"
            raise ZabbixTransportError(message) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = self._redact(str(getattr(exc, "reason", exc)))
            raise ZabbixTransportError(f"cannot reach Zabbix endpoint for {method}: {reason}") from exc
        if len(raw) > self.max_response_bytes:
            raise ZabbixTransportError(
                f"Zabbix response for {method} exceeds the configured size limit"
            )
        payload = _parse_rpc_body(raw)
        if "error" in payload:
            error = payload.get("error")
            if not isinstance(error, dict):
                raise ZabbixTransportError("Zabbix returned a malformed error object")
            code = error.get("code", "unknown")
            message = self._redact(str(error.get("message", "Zabbix API error")))
            data = error.get("data")
            if data is not None:
                data = self._redact(str(data))
            raise ZabbixAPIError(method, code, message, data)
        return _validate_rpc_response(payload, request_id)

    def _session(self) -> str:
        with self._lock:
            if self._session_token:
                return self._session_token
            if not self._username or not self._password:
                raise ZabbixTransportError("no Zabbix credential is configured")
            token = self._send(
                "user.login",
                {"username": self._username, "password": self._password},
                None,
            )
            if not isinstance(token, str) or not token:
                raise ZabbixTransportError("Zabbix user.login returned no session token")
            self._session_token = token
            return token

    def version(self) -> str:
        """Return the Zabbix API version without sending credentials."""
        result = self._send("apiinfo.version", [], None)
        if not isinstance(result, str) or not result:
            raise ZabbixTransportError("Zabbix apiinfo.version returned an unexpected value")
        return result

    def call(self, method: str, params: Any = None) -> Any:
        """Call an authenticated Zabbix API method."""
        if self._api_token:
            auth_header = f"Bearer {self._api_token}"
        else:
            auth_header = f"Bearer {self._session()}"
        return self._send(method, params, auth_header)

    def close(self) -> None:
        """Best-effort session logout. Never raises."""
        with self._lock:
            token = self._session_token
            self._session_token = None
        if token:
            try:
                self._send("user.logout", [], f"Bearer {token}")
            except Exception:  # noqa: BLE001 - logout is best effort
                pass
