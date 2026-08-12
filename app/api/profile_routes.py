from fastapi import APIRouter, Request, Depends
from fastapi.responses import HTMLResponse

from app.api.dependencies import require_roles
from app.models.domain import User, UserRole

router = APIRouter(tags=["User Profiles"])


@router.get("/student/profile", response_class=HTMLResponse)
async def student_profile_page(
    request: Request,
    user: User = Depends(require_roles([UserRole.STUDENT]))
):
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="profile.html",
        context={"user": user, "active_page": "student_profile"}
    )


@router.get("/teacher/profile", response_class=HTMLResponse)
async def teacher_profile_page(
    request: Request,
    user: User = Depends(require_roles([UserRole.TEACHER]))
):
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="profile.html",
        context={"user": user, "active_page": "teacher_profile"}
    )


@router.get("/coordinator/profile", response_class=HTMLResponse)
async def coordinator_profile_page(
    request: Request,
    user: User = Depends(require_roles([UserRole.COORDINATOR]))
):
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="profile.html",
        context={"user": user, "active_page": "coordinator_profile"}
    )


@router.get("/admin/profile", response_class=HTMLResponse)
async def admin_profile_page(
    request: Request,
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="profile.html",
        context={"user": user, "active_page": "admin_profile"}
    )
