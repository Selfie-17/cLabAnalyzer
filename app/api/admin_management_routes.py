import os
from fastapi import APIRouter, Request, Depends, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.api.dependencies import require_roles
from app.models.domain import User, UserRole, Submission, ProblemPack
from app.config.settings import settings

router = APIRouter(prefix="/admin", tags=["Admin System Management"])


@router.get("/users", response_class=HTMLResponse)
async def admin_users_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    users = db.query(User).order_by(User.id).all()
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="admin/users.html",
        context={
            "user": user,
            "users_list": users,
            "active_page": "admin_users"
        }
    )


@router.get("/roles", response_class=HTMLResponse)
async def admin_roles_page(
    request: Request,
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="admin/roles.html",
        context={
            "user": user,
            "active_page": "admin_roles"
        }
    )


from sqlalchemy import text


@router.get("/system-health", response_class=HTMLResponse)
async def admin_system_health_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    # Check DB using executable text query
    try:
        db.execute(text("SELECT 1"))
        db_status = True
    except Exception:
        db_status = False

    # Check Gemini API Key configuration status
    gemini_key_configured = bool(settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.strip())

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="admin/system_health.html",
        context={
            "user": user,
            "db_status": db_status,
            "gemini_key_configured": gemini_key_configured,
            "provider": settings.MODEL_PROVIDER,
            "model": settings.GEMINI_MODEL,
            "active_page": "system_health"
        }
    )


@router.get("/ai-provider", response_class=HTMLResponse)
async def admin_ai_provider_page(
    request: Request,
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    gemini_configured = bool(settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.strip())
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="admin/ai_provider.html",
        context={
            "user": user,
            "provider": settings.MODEL_PROVIDER,
            "gemini_model": settings.GEMINI_MODEL,
            "gemini_configured": gemini_configured,
            "active_page": "ai_provider"
        }
    )


@router.get("/configuration", response_class=HTMLResponse)
async def admin_configuration_page(
    request: Request,
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    config_dict = {
        "APP_NAME": settings.APP_NAME,
        "APP_VERSION": settings.APP_VERSION,
        "ENVIRONMENT": settings.ENVIRONMENT,
        "MODEL_PROVIDER": settings.MODEL_PROVIDER,
        "GEMINI_MODEL": settings.GEMINI_MODEL,
        "LOG_LEVEL": settings.LOG_LEVEL,
        "GEMINI_API_KEY": "[PROTECTED - BACKEND ONLY]"
    }
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="admin/configuration.html",
        context={
            "user": user,
            "config_dict": config_dict,
            "active_page": "admin_config"
        }
    )


@router.get("/storage", response_class=HTMLResponse)
async def admin_storage_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    sub_count = db.query(Submission).count()
    pack_count = db.query(ProblemPack).count()
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="admin/storage.html",
        context={
            "user": user,
            "sub_count": sub_count,
            "pack_count": pack_count,
            "active_page": "admin_storage"
        }
    )
