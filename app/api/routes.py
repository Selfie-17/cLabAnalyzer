"""API Router package"""
from fastapi import APIRouter
from app.config.settings import settings

api_router = APIRouter(prefix="/api/v1")


@api_router.get("/health", tags=["Health"])
async def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "provider": settings.MODEL_PROVIDER
    }
