"""Inbound authentication: loopback-local or bearer token principals."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
from dataclasses import dataclass
from typing import Iterable

from .errors import AuthenticationError
from .settings import Settings


@dataclass(frozen=True)
class Principal:
    name: str
    role: str
    authenticated_by: str  # "loopback" | "stdio" | "bearer"


def is_loopback_remote(remote_host: str | None) -> bool:
    if not remote_host:
        return False
    host = remote_host.strip().strip("[]").lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def extract_bearer_token(header_value: str | None) -> str | None:
    if not isinstance(header_value, str):
        return None
    value = header_value.strip()
    if value.lower().startswith("bearer "):
        token = value[7:].strip()
        return token or None
    return None


def token_sha256(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class AuthManager:
    """Authenticate an inbound caller against the settings registry."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def authenticate(
        self,
        *,
        bearer_token: str | None = None,
        remote_host: str | None = None,
        transport: str = "local",
    ) -> Principal:
        if transport in {"stdio", "local", "acps"}:
            return Principal(
                name=self.settings.local_principal,
                role=self.settings.local_role,
                authenticated_by=transport,
            )
        if self.settings.auth_mode == "bearer":
            if not bearer_token:
                raise AuthenticationError(
                    "a bearer token is required", reason_code="AUTHENTICATION_REQUIRED"
                )
            candidate = token_sha256(bearer_token).encode("ascii")
            for credential in self.settings.principals:
                expected = credential.token_sha256.encode("ascii")
                if hmac.compare_digest(candidate, expected):
                    return Principal(name=credential.name, role=credential.role, authenticated_by="bearer")
            raise AuthenticationError("invalid bearer token", reason_code="INVALID_TOKEN")
        if not is_loopback_remote(remote_host):
            raise AuthenticationError(
                "loopback mode only accepts local callers",
                reason_code="LOOPBACK_ONLY",
            )
        return Principal(
            name=self.settings.local_principal,
            role=self.settings.local_role,
            authenticated_by="loopback",
        )

    def public_principals(self) -> Iterable[dict[str, str]]:
        """Names and roles only (never token digests)."""
        for credential in self.settings.principals:
            yield {"name": credential.name, "role": credential.role}
        if self.settings.auth_mode == "loopback":
            yield {"name": self.settings.local_principal, "role": self.settings.local_role}
