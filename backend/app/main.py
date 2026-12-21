import json
import logging
from time import monotonic

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from .cart import CartError
from .cart_api import router as cart_router
from .catalogue import DiscoveryError
from .db import settings
from .discovery_api import router as catalogue_router
from .routes import router

app = FastAPI(title="Twiggy Genie")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)
app.include_router(router)
app.include_router(cart_router)
app.include_router(catalogue_router)
logger = logging.getLogger("twiggy")
logger.setLevel(logging.INFO)
logger.addHandler(logging.StreamHandler())
logger.propagate = False


@app.exception_handler(CartError)
async def cart_error(request: Request, exc: CartError):
    return JSONResponse(
        {"error": {"status": exc.status, "code": exc.code, **exc.details}},
        status_code=exc.status,
    )


@app.exception_handler(DiscoveryError)
async def discovery_error(request: Request, exc: DiscoveryError):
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
    event = {"environment": settings.environment, "method": request.method}
    try:
        response = await call_next(request)
    except Exception as exc:  # noqa: BLE001 - redact unexpected errors at the HTTP boundary
        event["exception"] = type(exc).__name__
        response = JSONResponse(
            {"error": {"status": 500, "code": "internal_error"}}, status_code=500
        )
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    event.update(
        route=getattr(request.scope.get("route"), "path", "unknown"),
        status=response.status_code,
        duration_ms=round((monotonic() - start) * 1000, 2),
    )
    logger.info(json.dumps(event))
    return response


@app.get("/health")
@app.get("/api/v1/health")
def health():
    return {"status": "ok"}
