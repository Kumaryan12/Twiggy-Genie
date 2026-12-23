"""Bound the JSON envelope before FastAPI parses or validates it."""

import json
from math import isfinite

from starlette.requests import Request
from starlette.responses import JSONResponse

MAX_BODY = 16384
MAX_QUERY = 4096


def unique_fields(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Repeated field")
    return data


def valid_scalars(value):
    if isinstance(value, str):
        value.encode("utf-8")
        return "\x00" not in value
    if isinstance(value, float):
        return isfinite(value)
    if isinstance(value, dict):
        return all(valid_scalars(k) and valid_scalars(v) for k, v in value.items())
    if isinstance(value, list):
        return all(valid_scalars(v) for v in value)
    return True


class RequestLimits:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        request = Request(scope, receive)

        async def reject(status, code):
            scope["state"]["decision"] = code
            await JSONResponse(
                {"error": {"status": status, "code": code}}, status_code=status
            )(scope, receive, send)

        if len(scope["query_string"]) > MAX_QUERY or len(scope["path"]) > 512:
            return await reject(414, "uri_too_long")
        params = request.query_params
        if params:
            path = scope["path"]
            is_filter = (
                path == "/api/restaurants/search"
                or path.endswith("/menu")
                or path.startswith("/api/dishes/")
            )
            if (
                not is_filter
                and not (
                    request.method == "GET"
                    and path.endswith("/events")
                    and set(params) == {"after"}
                )
                and not (path == "/api/orders" and request.method == "GET")
                and not (
                    (path.startswith("/api/cart") or path.startswith("/api/groups/"))
                    and request.method == "DELETE"
                )
            ):
                return await reject(422, "invalid_input")
            if any(
                len(params.getlist(k)) > 1 and k != "exclude_allergens" for k in params
            ):
                return await reject(
                    422, "invalid_filters" if is_filter else "invalid_input"
                )
        if len(request.headers.getlist("authorization")) > 1:
            return await reject(401, "invalid_token")
        try:
            if int(request.headers.get("content-length", "0")) > MAX_BODY:
                return await reject(413, "request_too_large")
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > MAX_BODY:
                    return await reject(413, "request_too_large")
                body.extend(chunk)
            if body and (
                request.method not in {"POST", "PATCH"}
                or not valid_scalars(
                    json.loads(body.decode("utf-8"), object_pairs_hook=unique_fields)
                )
            ):
                return await reject(422, "invalid_input")
        except (ValueError, RecursionError):
            return await reject(422, "invalid_input")
        consumed = False

        async def replay():
            nonlocal consumed
            if consumed:
                return await receive()
            consumed = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)
