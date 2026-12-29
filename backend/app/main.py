import logging
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api_health import router as health_router
from app.core.config import Settings, get_settings, validate_production_settings
from app.core.exceptions import AppError
from app.core.logging import configure_logging, request_id_ctx
from app.core.rate_limit import InMemoryRateLimiter, rate_limit_exceeded_response
from app.modules.accounts.router import router as accounts_router
from app.modules.approvals.router import router as approvals_router
from app.modules.audit.monitoring_router import router as monitoring_router
from app.modules.audit.router import router as activity_router
from app.modules.auth.router import router as auth_router
from app.modules.automation.router import router as automations_router
from app.modules.contacts.router import router as contacts_router
from app.modules.crm.router import router as crm_router
from app.modules.deduplication.router import router as deduplication_router
from app.modules.demo.router import router as demo_router
from app.modules.enrichment.router import router as enrichment_router
from app.modules.ingestion.router import router as ingestion_router
from app.modules.jobs.router import router as jobs_router
from app.modules.organizations.router import router as organizations_router
from app.modules.research.router import router as research_router
from app.modules.scoring.router import router as scoring_router
from app.modules.webhooks.router import router as webhooks_router

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """FastAPI application factory."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)
    for issue in validate_production_settings(cfg):
        logger.error("Production configuration issue", extra={"issue": issue})

    rate_limiter = InMemoryRateLimiter(max_requests=cfg.rate_limit_per_minute, window_seconds=60)

    app = FastAPI(
        title=cfg.app_name,
        version="0.1.0",
        debug=cfg.debug,
        openapi_url=f"{cfg.api_v1_prefix}/openapi.json",
        docs_url=f"{cfg.api_v1_prefix}/docs",
        redoc_url=f"{cfg.api_v1_prefix}/redoc",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Organization-Id",
            "X-Demo-Mode",
            "X-Request-ID",
        ],
    )

    @app.middleware("http")
    async def request_context_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        req_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:12]}"
        token = request_id_ctx.set(req_id)
        try:
            if cfg.app_env != "test" and not request.url.path.startswith(
                f"{cfg.api_v1_prefix}/health"
            ):
                client_ip = request.client.host if request.client else "unknown"
                allowed, retry_after = rate_limiter.is_allowed(client_ip)
                if not allowed:
                    return rate_limit_exceeded_response(request, retry_after)

            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            if cfg.app_env == "production":
                response.headers["Strict-Transport-Security"] = (
                    "max-age=63072000; includeSubDomains; preload"
                )
            return response
        finally:
            request_id_ctx.reset(token)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "Unhandled API exception",
            extra={"path": request.url.path, "method": request.method},
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": "An unexpected internal error occurred.",
                    "details": None,
                    "request_id": request_id_ctx.get(),
                }
            },
        )

    @app.exception_handler(AppError)
    async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                    "request_id": request_id_ctx.get(),
                }
            },
        )

    app.include_router(health_router, prefix=cfg.api_v1_prefix)
    app.include_router(auth_router, prefix=cfg.api_v1_prefix)
    app.include_router(organizations_router, prefix=cfg.api_v1_prefix)
    app.include_router(accounts_router, prefix=cfg.api_v1_prefix)
    app.include_router(contacts_router, prefix=cfg.api_v1_prefix)
    app.include_router(ingestion_router, prefix=cfg.api_v1_prefix)
    app.include_router(deduplication_router, prefix=cfg.api_v1_prefix)
    app.include_router(enrichment_router, prefix=cfg.api_v1_prefix)
    app.include_router(scoring_router, prefix=cfg.api_v1_prefix)
    app.include_router(research_router, prefix=cfg.api_v1_prefix)
    app.include_router(activity_router, prefix=cfg.api_v1_prefix)
    app.include_router(approvals_router, prefix=cfg.api_v1_prefix)
    app.include_router(automations_router, prefix=cfg.api_v1_prefix)
    app.include_router(crm_router, prefix=cfg.api_v1_prefix)
    app.include_router(jobs_router, prefix=cfg.api_v1_prefix)
    app.include_router(webhooks_router, prefix=cfg.api_v1_prefix)
    app.include_router(monitoring_router, prefix=cfg.api_v1_prefix)
    app.include_router(demo_router, prefix=cfg.api_v1_prefix)
    logger.info("FastAPI application initialized", extra={"env": cfg.app_env})
    return app


app = create_app()
