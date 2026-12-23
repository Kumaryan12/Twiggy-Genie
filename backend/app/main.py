import json
import logging
from time import monotonic
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError
from starlette.exceptions import HTTPException

from .cart import CartError
from .cart_api import router as cart_router
from .catalogue import DiscoveryError
from .db import settings
from .discovery_api import router as catalogue_router
from .genie_api import router as genie_router
from .group_api import router as group_router
from .mcp_server import ProtocolBoundary, lifespan
from .order_api import router as order_router
from .readiness import ready
from .request_limits import RequestLimits
from .routes import router

production = settings.environment == "production"
app = FastAPI(
    title="Twiggy Genie",
    lifespan=lifespan,
    docs_url=None if production else "/docs",
    redoc_url=None if production else "/redoc",
    openapi_url=None if production else "/openapi.json",
)
app.add_api_route("/ready", ready, methods=["GET"], include_in_schema=False)
app.add_middleware(RequestLimits)
app.add_middleware(
    CORSMiddleware,
    expose_headers=["Idempotency-Replayed", "X-Request-ID"],
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)
app.include_router(router)
app.include_router(genie_router)
app.include_router(cart_router)
app.include_router(order_router)
app.include_router(group_router)
app.include_router(catalogue_router)
logger = logging.getLogger("twiggy")
logger.setLevel(logging.INFO)
logger.addHandler(logging.StreamHandler())
logger.propagate = False


@app.exception_handler(CartError)
async def cart_error(request: Request, exc: CartError):
    request.state.decision = exc.code
    return JSONResponse(
        {"error": {"status": exc.status, "code": exc.code, **exc.details}},
        status_code=exc.status,
    )


@app.exception_handler(DiscoveryError)
async def discovery_error(request: Request, exc: DiscoveryError):
    request.state.decision = exc.code
    return JSONResponse(
        {"error": {"status": exc.status, "code": exc.code}}, status_code=exc.status
    )


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    code = (
        "unsupported_allergen"
        if any(e["type"] == "unsupported_allergen" for e in errors)
        else "invalid_input"
    )
    if any(
        e["type"] == "invalid_coordinates" or set(e["loc"]) & {"latitude", "longitude"}
        for e in errors
    ):
        code = "invalid_coordinates"
    elif code == "invalid_input" and any(e["loc"][0] == "query" for e in errors):
        code = "invalid_filters"
    if request.url.path.startswith("/api/cart"):
        if any("quantity" in e["loc"] for e in errors):
            code = "invalid_quantity"
        elif request.url.path.endswith("/constraints") and code == "invalid_input":
            code = "invalid_cart_constraint"
        elif code == "invalid_filters":
            code = "invalid_input"
    if request.url.path == "/api/orders/place" and any(
        e["type"] == "missing" and "confirmation_id" in e["loc"] for e in errors
    ):
        code = "confirmation_required"
    request.state.decision = code
    return JSONResponse(
        {
            "error": {
                "status": 422,
                "code": code,
                "fields": [list(e["loc"]) for e in errors],
            }
        },
        status_code=422,
    )


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    return JSONResponse(
        {
            "error": {
                "status": exc.status_code,
                "code": {404: "not_found", 405: "method_not_allowed"}.get(
                    exc.status_code, exc.detail
                ),
            }
        },
        status_code=exc.status_code,
        headers=exc.headers,
    )


@app.middleware("http")
async def log_request(request: Request, call_next):
    start = monotonic()
    request_id = uuid4().hex
    event = {
        "request_id": request_id,
        "environment": settings.environment,
        "method": request.method,
    }
    try:
        response = await call_next(request)
    except DBAPIError as exc:
        state = getattr(exc.orig, "sqlstate", None)
        event["sqlstate"] = state
        status = 503 if state in {"40001", "40P01", "55P03", "57014"} else 500
        code = "transaction_conflict" if status == 503 else "database_error"
        request.state.decision = code
        response = JSONResponse(
            {"error": {"status": status, "code": code}}, status_code=status
        )
    except Exception as exc:  # noqa: BLE001 - redact unexpected errors at the HTTP boundary
        event["exception"] = type(exc).__name__
        response = JSONResponse(
            {"error": {"status": 500, "code": "internal_error"}}, status_code=500
        )
    response.headers["X-Request-ID"] = request_id
    service = getattr(request.state, "service", None)
    if service and hasattr(service, "decision"):
        op, valid, reasons = service.decision
        event.update(
            operation=op,
            decision="replayed" if service.replayed else "accepted",
            valid=valid,
            reasons=reasons,
        )
        if op != "view":
            response.headers["Idempotency-Replayed"] = str(service.replayed).lower()
    checkout = getattr(request.state, "checkout", None)
    if checkout and response.status_code < 300:
        event["superseded"] = checkout.superseded
        if request.url.path.endswith("/preview"):
            event["decision"] = "preview_created"
        elif response.status_code == 202:
            event["decision"] = "additional_confirmation_required"
        else:
            event["decision"] = (
                "order_replayed" if checkout.replayed else "order_placed"
            )
    if hasattr(request.state, "decision"):
        event["decision"] = request.state.decision
    if response.status_code in (401, 403):
        event["decision"] = "authorization_failure"
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    event.update(
        route=getattr(request.scope.get("route"), "path", "unknown"),
        status=response.status_code,
        duration_ms=round((monotonic() - start) * 1000, 2),
    )
    logger.info(json.dumps(event))
    return response


app.add_middleware(ProtocolBoundary)


@app.get("/health")
@app.get("/api/v1/health")
def health():
    return {"status": "ok"}
