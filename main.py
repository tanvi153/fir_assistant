"""
app/main.py
-----------
FastAPI application factory.
Registers routers, middleware, startup/shutdown lifecycle hooks.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.core.logging import get_logger, setup_logging

setup_logging()
logger = get_logger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown events."""
    logger.info("🚀 Starting %s v%s [%s]", settings.app_title, settings.app_version, settings.app_env)
    yield
    logger.info("🛑 Shutting down %s", settings.app_title)


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_title,
        version=settings.app_version,
        description=(
            "AI-powered voice-first FIR (First Information Report) assistant. "
            "Accepts complaints via WhatsApp (voice/text), generates structured FIRs, "
            "maps IPC/BNS sections, and locates nearest police stations."
        ),
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        lifespan=lifespan,
    )

    # ── Middleware ────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if not settings.is_production else [],
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    if settings.is_production:
        app.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=["*.yourdomain.com", "localhost"],
        )

    # ── Routers ───────────────────────────────────────────────
    app.include_router(api_router)

    return app


app = create_app()
