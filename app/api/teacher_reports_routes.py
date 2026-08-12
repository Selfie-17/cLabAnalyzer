from fastapi import APIRouter, Request, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.api.dependencies import require_roles
from app.models.domain import User, UserRole, Submission, ProblemPack

router = APIRouter(prefix="/teacher/reports", tags=["Teacher Reports"])


@router.get("", response_class=HTMLResponse)
async def teacher_reports_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER]))
):
    total_subs = db.query(Submission).count()
    packs_count = db.query(ProblemPack).count()

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="teacher/reports.html",
        context={
            "user": user,
            "total_subs": total_subs,
            "packs_count": packs_count,
            "active_page": "teacher_reports"
        }
    )
