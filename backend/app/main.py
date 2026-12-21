import json
import logging
from pathlib import Path
from time import monotonic

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.exceptions import HTTPException


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env", extra="ignore"
    )
    environment: str = "development"
    cors_origins: list[str] = ["http://localhost:3000"]


settings = Settings()
app = FastAPI(title="Twiggy Genie")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins)
logger = logging.getLogger("twiggy")
logger.setLevel(logging.INFO)
logger.addHandler(logging.StreamHandler())
logger.propagate = False


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    return JSONResponse({"error": {"status": exc.status_code, "message": exc.detail}},
                        status_code=exc.status_code, headers=exc.headers)


@app.middleware("http")
async def log_request(request: Request, call_next):
    start = monotonic()
    event = {"environment": settings.environment, "method": request.method}
    try:
        response = await call_next(request)
    except Exception as exc:
        event["exception"] = type(exc).__name__
        response = JSONResponse(
            {"error": {"status": 500, "message": "Internal server error"}}, status_code=500
        )
    event.update(route=getattr(request.scope.get("route"), "path", "unknown"),
                 status=response.status_code, duration_ms=round((monotonic()-start)*1000, 2))
    logger.info(json.dumps(event))
    return response


@app.get("/health")
@app.get("/api/v1/health")
def health():
    return {"status": "ok"}
