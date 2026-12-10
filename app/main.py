"""FastAPI application entrypoint for the Enterprise System Integration API Gateway."""

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.logging_config import configure_logging
from app.routers import health, inventory, logs, orders, tickets
from app.services.seed_service import seed_initial_inventory

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger("api_gateway")


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize database schema and seed initial Eastern Province inventory."""
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        inserted = seed_initial_inventory(db)
        if inserted:
            logger.info("Seeded initial Eastern Province inventory", extra={"records_inserted": inserted})
    logger.info("API Gateway startup complete", extra={"environment": settings.environment})
    yield
    logger.info("API Gateway shutting down")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Production-grade RESTful integration gateway connecting ERP purchase/material orders "
        "(JSON & legacy XML), plant inventory across Dammam, Khobar, Jubail, and Dhahran, "
        "and ITSM ticket auto-escalation (GLPI/ServiceNow) with full SQL audit logging."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def structured_request_logging(request: Request, call_next):
    """Attach a correlation ID and emit structured JSON request logs."""
    correlation_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
    request.state.correlation_id = correlation_id
    start = time.perf_counter()

    response = await call_next(request)
    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    response.headers["X-Correlation-ID"] = correlation_id

    logger.info(
        "HTTP request processed",
        extra={
            "correlation_id": correlation_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "latency_ms": latency_ms,
        },
    )
    return response


app.include_router(health.router)
app.include_router(inventory.router)
app.include_router(orders.router)
app.include_router(tickets.router)
app.include_router(logs.router)
