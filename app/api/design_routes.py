from fastapi import APIRouter, Request, Depends
from fastapi.responses import HTMLResponse
from app.api.dependencies import get_current_user_optional

router = APIRouter(tags=["Design System"])


@router.get("/design-system", response_class=HTMLResponse)
async def design_system_page(request: Request, current_user = Depends(get_current_user_optional)):
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="components_showcase.html",
        context={
            "app_name": "C Lab System",
            "user": current_user,
            "active_page": "design_system",
            "flash_message": {"type": "info", "text": "Welcome to the Jinja2 Reusable Component Design System!"}
        }
    )
