"""Separate protocol boundary for the exact Streamable HTTP path."""

import json
import logging
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

from anyio import to_thread
from fastapi import HTTPException
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.lowlevel import Server
from mcp.server.transport_security import (
    TransportSecurityMiddleware,
    TransportSecuritySettings,
)
from sqlalchemy.orm import Session
from starlette.datastructures import MutableHeaders
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import ClientDisconnect, Request
from starlette.responses import Response

from . import db
from .db import settings
from .mcp_tools import DEFINITIONS, call_tool, list_tools
from .request_limits import MAX_BODY, MAX_QUERY, unique_fields, valid_scalars
from .security import authenticate
from .simulator import lifespan as simulator


class EvaluationVerifier(TokenVerifier):
    def __init__(self, engine):
        self.engine = engine

    def subject(self, token):
        with Session(self.engine) as session:
            return str(authenticate(token, session).id)

    async def verify_token(self, token):
        try:
            uid = await to_thread.run_sync(self.subject, token)
        except HTTPException:
            return None
        return AccessToken(
            token=token,
            subject=uid,
            client_id="twiggy",
            scopes=[],
            resource=settings.jwt_audience,
        )


@asynccontextmanager
async def lifespan(app):
    # SDK warnings can contain untrusted headers or validation details.
    sdk = logging.getLogger("mcp.server")
    if not sdk.handlers:
        sdk.addHandler(logging.NullHandler())
    sdk.propagate = False
    security = TransportSecuritySettings(
        allowed_hosts=settings.mcp_allowed_hosts,
        allowed_origins=settings.mcp_allowed_origins,
    )
    server = Server(
        "Twiggy Genie",
        on_list_tools=list_tools,
        on_call_tool=call_tool,
        get_tool_input_schema=lambda name: (
            DEFINITIONS[name].input_schema if name in DEFINITIONS else None
        ),
    )
    transport = server.streamable_http_app(
        json_response=True,
        stateless_http=True,
        max_request_body_size=MAX_BODY,
        transport_security=security,
    )
    app.state.mcp_security = TransportSecurityMiddleware(security)
    app.state.mcp = CORSMiddleware(
        transport,
        allow_origins=settings.mcp_allowed_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "MCP-Protocol-Version",
            "MCP-Session-Id",
            "MCP-Method",
            "MCP-Name",
            "Last-Event-ID",
        ],
        expose_headers=["X-Request-ID", "WWW-Authenticate", "MCP-Protocol-Version"],
    )
    async with simulator(app), server.session_manager.run():
        from .genie_api import shutdown

        try:
            yield
        finally:
            await shutdown()


class ProtocolBoundary:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] != "/mcp":
            return await self.app(scope, receive, send)
        request = Request(scope, receive)
        request.state.correlation = uuid4().hex
        started = False

        async def respond(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = MutableHeaders(scope=message)
                headers["Cache-Control"] = "no-store"
                headers["X-Request-ID"] = request.state.correlation
            await send(message)

        try:
            await self.handle(request, receive, respond)
        except ClientDisconnect:
            return
        except Exception:  # noqa: BLE001 - never forward SDK internals
            logging.getLogger("twiggy").error(
                json.dumps(
                    {"event": "mcp_failure", "request_id": request.state.correlation}
                )
            )
            if not started:
                await Response(status_code=500)(scope, receive, respond)

    async def handle(self, request, receive, send):
        scope = request.scope
        state = request.app.state

        async def reject(status, headers=None):
            await Response(status_code=status, headers=headers)(scope, receive, send)

        invalid = await state.mcp_security.validate_request(request)
        if invalid:
            return await invalid(scope, receive, send)
        if scope["query_string"]:
            return await reject(414 if len(scope["query_string"]) > MAX_QUERY else 400)
        if (
            request.method == "OPTIONS"
            and "access-control-request-method" in request.headers
            and "origin" in request.headers
        ):
            return await state.mcp(scope, receive, send)
        auth = request.headers.getlist("authorization")
        scheme, _, token = auth[0].partition(" ") if len(auth) == 1 else ("", "", "")
        verified = None
        if scheme.lower() == "bearer" and token and not any(c.isspace() for c in token):
            verified = await EvaluationVerifier(db.engine).verify_token(token)
        if not verified:
            return await reject(401, {"WWW-Authenticate": "Bearer"})
        request.state.uid = UUID(verified.subject)
        request.state.engine = db.engine
        if request.method != "POST":
            return await state.mcp(scope, receive, send)
        try:
            if int(request.headers.get("content-length", "0")) > MAX_BODY:
                return await reject(413)
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > MAX_BODY:
                    return await reject(413)
                body.extend(chunk)
            if not valid_scalars(
                json.loads(body.decode(), object_pairs_hook=unique_fields)
            ):
                return await reject(400)
        except (ValueError, RecursionError):
            return await reject(400)
        consumed = False

        async def replay():
            nonlocal consumed
            if consumed:
                return await receive()
            consumed = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await state.mcp(scope, replay, send)
