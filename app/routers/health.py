"""Health check router."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.schemas import HealthResponse

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Service and database health check",
)
def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Verify API Gateway readiness and SQL database connectivity."""
    db_status = "connected"
    http_status = status.HTTP_200_OK
    overall = "healthy"

    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "disconnected"
        overall = "unhealthy"
        http_status = status.HTTP_503_SERVICE_UNAVAILABLE

    payload = HealthResponse(
        status=overall,
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        database=db_status,
        timestamp=datetime.now(UTC),
    )
    return JSONResponse(status_code=http_status, content=payload.model_dump(mode="json"))
