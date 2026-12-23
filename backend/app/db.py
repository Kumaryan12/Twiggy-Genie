from pathlib import Path
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        extra="ignore",
        hide_input_in_errors=True,
    )
    earth_radius_km: float = Field(default=6371, gt=0, le=10000, allow_inf_nan=False)
    delivery_speed_kmh: float = Field(default=20, ge=0.1, le=300, allow_inf_nan=False)
    road_distance_multiplier: float = Field(
        default=1.3, ge=1, le=10, allow_inf_nan=False
    )
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = Field("openai/gpt-oss-20b", pattern=r"^[a-zA-Z0-9._/-]{1,100}$")
    groq_fallback_model: str = Field("", pattern=r"^[a-zA-Z0-9._/-]{0,100}$")
    genie_mcp_url: str = "http://127.0.0.1:8000/mcp"
    genie_max_tool_calls: int = Field(12, ge=2, le=24)
    genie_max_model_calls: int = Field(8, ge=1, le=12)
    genie_max_turn_seconds: int = Field(60, ge=2, le=120)
    genie_max_history_tokens: int = Field(12000, ge=2048, le=24000)
    genie_approval_key: SecretStr = SecretStr("")

    port: int = Field(8000, ge=1, le=65535)
    weather_recommendations_enabled: bool = False
    db_pool_size: int = Field(5, ge=1, le=20)
    db_max_overflow: int = Field(5, ge=0, le=20)

    @model_validator(mode="after")
    def deployment(self):
        if "genie_mcp_url" not in self.model_fields_set:
            self.genie_mcp_url = f"http://127.0.0.1:{self.port}/mcp"
        endpoint = urlsplit(self.genie_mcp_url)
        loopback = self.genie_mcp_url == f"http://127.0.0.1:{self.port}/mcp"
        if (
            not endpoint.hostname
            or endpoint.username is not None
            or endpoint.query
            or endpoint.fragment
            or endpoint.path != "/mcp"
            or (endpoint.scheme != "https" and not loopback)
        ):
            raise ValueError(
                "Configure an HTTPS MCP URL or the exact local PORT endpoint"
            )
        if self.environment == "production":
            if not self.database_url.get_secret_value():
                raise ValueError("Production requires DATABASE_URL")
            if len(self.jwt_secret.get_secret_value().strip().encode()) < 32:
                raise ValueError(
                    "Production requires JWT_SECRET with at least 32 bytes"
                )
            try:
                Fernet(self.genie_approval_key.get_secret_value().encode())
            except (ValueError, TypeError):
                raise ValueError(
                    "Production requires a valid persistent GENIE_APPROVAL_KEY"
                ) from None
            required_host = endpoint.netloc
            if required_host not in self.mcp_allowed_hosts or any(
                "*" in host for host in self.mcp_allowed_hosts
            ):
                raise ValueError(
                    "Production MCP hosts must explicitly allow the Genie endpoint"
                )
            for origin in self.cors_origins + self.mcp_allowed_origins:
                u = urlsplit(origin)
                if (
                    u.scheme != "https"
                    or not u.hostname
                    or u.username is not None
                    or u.path
                    or u.query
                    or u.fragment
                    or "*" in origin
                ):
                    raise ValueError(
                        "Production allowed origins must be exact HTTPS origins"
                    )
        return self

    environment: str = "development"
    mcp_allowed_hosts: list[str] = ["127.0.0.1:8000", "localhost:8000"]
    mcp_allowed_origins: list[str] = [
        "http://localhost:6274",
        "http://127.0.0.1:6274",
        "http://localhost:3000",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    ]
    cors_origins: list[str] = ["http://localhost:3000"]
    database_url: SecretStr = SecretStr("")
    test_database_url: SecretStr = SecretStr("")
    jwt_secret: SecretStr = SecretStr("")
    jwt_issuer: str = Field(default="twiggy", min_length=1)
    jwt_audience: str = Field(default="twiggy-api", min_length=1)
    order_simulator_enabled: bool = True
    order_simulation_speed: int = Field(default=60, ge=1, le=3600)
    order_simulator_poll_seconds: float = Field(
        default=1, ge=0.1, le=60, allow_inf_nan=False
    )
    order_simulator_batch_size: int = Field(default=50, ge=1, le=500)
    confirmation_ttl_seconds: int = Field(default=300, ge=1, le=1800)
    jwt_ttl_minutes: int = Field(default=60, ge=1, le=1440)


settings = Settings()


def db_url(secret):
    url = make_url(secret.get_secret_value())
    if url.get_backend_name() not in ("postgres", "postgresql"):
        raise ValueError("PostgreSQL is required")
    return url.set(drivername="postgresql+psycopg")


engine = (
    create_engine(
        db_url(settings.database_url),
        pool_pre_ping=True,
        hide_parameters=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=5,
        connect_args={"connect_timeout": 5},
    )
    if settings.database_url.get_secret_value()
    else None
)


def session():
    if engine is None:
        raise RuntimeError("Configure DATABASE_URL")
    with Session(engine, expire_on_commit=False) as db:
        yield db
