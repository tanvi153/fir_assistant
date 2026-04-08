"""
app/api/router.py
-----------------
Aggregates all API endpoint routers under a single prefix.
"""

from fastapi import APIRouter

from app.api.endpoints import fir, health, webhook

api_router = APIRouter()

api_router.include_router(health.router, tags=["Health"])
api_router.include_router(webhook.router, tags=["WhatsApp Webhook"])
api_router.include_router(fir.router, prefix="/api/v1", tags=["FIR"])
