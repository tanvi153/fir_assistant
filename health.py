"""
app/api/endpoints/health.py
---------------------------
Liveness and readiness health-check endpoints.
Used by load balancers, Kubernetes probes, and monitoring.
"""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter()
settings = get_settings()


@router.get("/health", tags=["Health"], summary="Liveness probe")
async def health_check() -> dict:
    return {
        "status": "ok",
        "service": settings.app_title,
        "version": settings.app_version,
        "environment": settings.app_env,
    }


@router.get("/health/ready", tags=["Health"], summary="Readiness probe — checks DB")
async def readiness_check(db: AsyncSession = Depends(get_db)) -> dict:
    try:
        await db.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception as e:
        db_status = f"error: {e}"

    return {
        "status": "ready" if db_status == "ok" else "degraded",
        "database": db_status,
    }
