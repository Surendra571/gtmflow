import logging
from datetime import UTC, datetime

import redis
from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.config import get_settings
from app.database.session import check_database_connection

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    service: str
    environment: str
    timestamp: str


class ReadinessResponse(BaseModel):
    status: str
    database: str
    redis: str
    timestamp: str


def check_redis_connection() -> bool:
    """Ping Redis broker/cache to verify connectivity."""
    settings = get_settings()
    try:
        client = redis.Redis.from_url(
            settings.redis_url,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
        )
        return bool(client.ping())
    except Exception:
        return False


@router.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
def health_check() -> HealthResponse:
    """Liveness endpoint confirming the API process is running."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        environment=settings.app_env,
        timestamp=datetime.now(UTC).isoformat(),
    )


@router.get("/health/ready", response_model=ReadinessResponse)
def readiness_check() -> JSONResponse:
    """Readiness endpoint verifying database and Redis connectivity."""
    db_ok = check_database_connection()
    redis_ok = check_redis_connection()
    payload = ReadinessResponse(
        status="ready" if db_ok else "degraded",
        database="connected" if db_ok else "unreachable",
        redis="connected" if redis_ok else "unreachable",
        timestamp=datetime.now(UTC).isoformat(),
    )
    code = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(content=payload.model_dump(), status_code=code)
