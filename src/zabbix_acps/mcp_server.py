"""MCP compatibility bridge for the governed connector core."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import CallToolResult, TextContent, Tool
from starlette.applications import Starlette
from starlette.routing import Route

from .auth import extract_bearer_token
from .catalog import CAPABILITIES, CAPABILITY_BY_MCP_NAME, CONNECTOR_ID, CONNECTOR_VERSION
from .errors import ConnectorError
from .service import ZabbixService
from .settings import Settings, is_loopback_host

logger = logging.getLogger("zabbix_acps.mcp_server")
MCP_INSTRUCTIONS = (
    "Governed Zabbix connector. Call zabbix_acps_whoami then zabbix_acps_server_status; "
    "prefer curated zabbix_acps_* tools and search zabbix_acps_wiki_search for workflows. "
    "Every decision is RBAC-checked and recorded in the local audit chain."
)


def build_mcp_server(service: ZabbixService) -> Server:
    """Create a low-level MCP server exposing the 32 capabilities as tools."""
    server = Server(
        CONNECTOR_ID,
        version=CONNECTOR_VERSION,
        instructions=MCP_INSTRUCTIONS,
    )

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        return [
            Tool(
                name=spec.mcp_name,
                title=spec.title,
                description=spec.description,
                inputSchema=spec.input_schema,
            )
            for spec in CAPABILITIES
        ]

    @server.call_tool(validate_input=False)
    async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent] | CallToolResult:
        spec = CAPABILITY_BY_MCP_NAME.get(name)
        if spec is None:
            return CallToolResult(
                content=[TextContent(type="text", text=json.dumps({"error": f"unknown tool: {name}"}))],
                isError=True,
            )
        bearer_token: str | None = None
        remote_host: str | None = None
        transport = "stdio"
        try:
            request_context = server.request_context
            request = getattr(request_context, "request", None)
        except LookupError:  # pragma: no cover - protected by the MCP framework
            request = None
        if request is not None:
            transport = "http"
            try:
                bearer_token = extract_bearer_token(request.headers.get("authorization"))
                remote_host = request.client.host if request.client else None
            except Exception:  # noqa: BLE001 - absent/invalid metadata is denied by auth
                bearer_token = None
                remote_host = None
        try:
            result = await asyncio.to_thread(
                service.invoke,
                spec.id,
                arguments,
                bearer_token=bearer_token,
                remote_host=remote_host,
                transport=transport,
            )
        except ConnectorError as exc:
            logger.info("tool %s failed: %s", name, exc)
            return CallToolResult(
                content=[TextContent(type="text", text=json.dumps(
                    {"error_type": type(exc).__name__, "message": str(exc)}, ensure_ascii=False
                ))],
                isError=True,
            )
        except Exception as exc:  # noqa: BLE001 - JSON-RPC tool failures must be returned, not crash the session
            logger.exception("unexpected MCP tool failure for %s", name)
            return CallToolResult(
                content=[TextContent(type="text", text=json.dumps(
                    {"error_type": type(exc).__name__, "message": "internal connector error"}
                ))],
                isError=True,
            )
        return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False, default=str))]

    return server


def _is_wildcard_bind(host: str) -> bool:
    return host.strip("[]").lower() in {"0.0.0.0", "::", ""}


def transport_security_for(
    host: str, port: int, *, auth_mode: str = "loopback"
) -> TransportSecuritySettings:
    """Host/Origin allow-list for the Streamable HTTP transport (DNS rebinding).

    Loopback binds accept only loopback Host header names.  A browser page on an
    attacker-controlled hostname that DNS-rebinds to 127.0.0.1 sends that name
    in Host/Origin and is rejected by the MCP SDK middleware.

    A wildcard bind (0.0.0.0 / ::) cannot predict the Host a legitimate client
    will use.  It is allowed only in bearer mode, where every tool call still
    needs a token; in that case Host allow-listing is disabled and the token is
    the boundary.  Prefer an explicit host whenever possible.
    """
    if auth_mode == "bearer" and _is_wildcard_bind(host):
        logger.warning("wildcard bearer bind: Host/Origin allow-list disabled; token is the boundary")
        return TransportSecuritySettings(enable_dns_rebinding_protection=False)
    if is_loopback_host(host):
        names = ["127.0.0.1", "localhost", "[::1]"]
    elif ":" in host and not host.startswith("["):
        names = [f"[{host}]"]
    else:
        names = [host]
    allowed_hosts = [f"{name}:{port}" for name in names]
    allowed_origins = [f"http://{item}" for item in allowed_hosts]
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=allowed_origins,
    )


def _default_loopback_security() -> TransportSecuritySettings:
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"],
        allowed_origins=["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"],
    )


def create_http_app(
    service: ZabbixService,
    *,
    stateless: bool = True,
    security_settings: TransportSecuritySettings | None = None,
) -> Starlette:
    """Build the Starlette app serving Streamable HTTP at /mcp."""
    mcp_server = build_mcp_server(service)
    manager = StreamableHTTPSessionManager(
        app=mcp_server,
        json_response=False,
        stateless=stateless,
        session_idle_timeout=1800,
        security_settings=security_settings or _default_loopback_security(),
    )

    from mcp.server.fastmcp.server import StreamableHTTPASGIApp

    endpoint = StreamableHTTPASGIApp(manager)

    @asynccontextmanager
    async def lifespan(_app: Starlette) -> AsyncIterator[None]:
        async with manager.run():
            yield

    return Starlette(
        routes=[Route("/mcp", endpoint=endpoint)],
        lifespan=lifespan,
    )


def _serve_stdio(service: ZabbixService) -> None:
    from mcp.server.stdio import stdio_server

    server = build_mcp_server(service)

    async def _run() -> None:
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())

    asyncio.run(_run())


def _serve_http(service: ZabbixService, host: str, port: int) -> None:
    import uvicorn

    app = create_http_app(service, security_settings=transport_security_for(host, port, auth_mode=service.settings.auth_mode))
    uvicorn.run(app, host=host, port=port, log_level="info")


def serve(
    *,
    transport: str = "streamable-http",
    host: str = "127.0.0.1",
    port: int = 8765,
    service: ZabbixService | None = None,
    settings: Settings | None = None,
) -> None:
    """Start the MCP bridge. Raises ConnectorError for unsafe configurations."""
    if transport not in {"streamable-http", "stdio"}:
        raise ConnectorError("transport must be 'streamable-http' or 'stdio'")
    settings = settings or (service.settings if service else Settings.from_env())
    if transport == "streamable-http" and not is_loopback_host(host) and settings.auth_mode != "bearer":
        raise ConnectorError(
            "refusing to bind a non-loopback MCP HTTP listener without bearer authentication"
        )
    service = service or ZabbixService(settings)
    if transport == "stdio":
        _serve_stdio(service)
    else:
        _serve_http(service, host, port)


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run the Zabbix ACPs MCP bridge")
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="streamable-http")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    serve(transport=args.transport, host=args.host, port=args.port)
    return 0
