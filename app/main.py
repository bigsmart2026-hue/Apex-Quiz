"""Main FastAPI application."""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from app.config.settings import get_settings
from app.api import api_router
from app.arena.realtime.app import router as arena_realtime_router
from app.share_preview import (
    build_share_page,
    decode_share_payload,
    get_index_html,
    public_base_url,
)
from app.middleware import (
    RequestIDMiddleware,
    LoggingMiddleware,
    RateLimitMiddleware,
    ErrorHandlingMiddleware,
    SecurityHeadersMiddleware,
)
from app.models.session import init_db, close_db
from app.services.cache import close_cache


settings = get_settings()

# Built Vite output (created by `npm run build`; present on Vercel).
FRONTEND_DIR = Path(__file__).resolve().parents[1] / "dist"

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    await init_db()
    logger.info("Database initialized")
    
    yield
    
    # Shutdown
    logger.info("Shutting down...")
    await close_db()
    await close_cache()
    logger.info("Shutdown complete")


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="AI-powered quiz generation from PDFs and text",
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        openapi_url="/openapi.json" if settings.DEBUG else None,
        lifespan=lifespan,
    )
    
    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Request-ID",
            "X-Arena-Participant",
        ],
    )
    
    # Custom middleware (order matters - outer to inner)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(ErrorHandlingMiddleware)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(LoggingMiddleware)
    app.add_middleware(RequestIDMiddleware)
    
    # Include API router
    app.include_router(api_router)
    app.include_router(arena_realtime_router)

    @app.get(
        "/share/{payload}",
        include_in_schema=False,
        response_class=HTMLResponse,
    )
    async def shared_result_preview(payload: str, request: Request) -> HTMLResponse:
        """Return the SPA shell with result-specific social preview metadata."""
        index_html = get_index_html()
        if not index_html:
            return HTMLResponse(
                "<h1>Shared result unavailable</h1>",
                status_code=503,
                headers={"Cache-Control": "no-store"},
            )

        scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
        host = (
            request.headers.get("x-forwarded-host")
            or request.headers.get("host")
            or request.url.netloc
        )
        base_url = public_base_url(scheme, host, str(request.base_url))
        page_url = f"{base_url}/share/{payload}"
        html = build_share_page(
            index_html,
            decode_share_payload(payload),
            page_url,
            f"{base_url}/logo-emblem-512.png",
        )
        return HTMLResponse(
            html,
            headers={
                "Cache-Control": "public, max-age=300, s-maxage=3600",
                "Content-Type": "text/html; charset=utf-8",
            },
        )

    # Serve the built Vite SPA when it exists. On Vercel the assets are also
    # promoted to the CDN; locally this lets a production build run on :8000.
    if FRONTEND_DIR.is_dir():
        app.frontend("/", directory=str(FRONTEND_DIR), fallback="index.html")

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        workers=1,
    )