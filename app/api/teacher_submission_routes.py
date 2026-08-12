from fastapi import APIRouter, Request, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.api.dependencies import require_roles
from app.models.domain import User, UserRole, Submission

router = APIRouter(prefix="/teacher/submissions", tags=["Teacher Submissions"])


@router.get("", response_class=HTMLResponse)
async def list_teacher_submissions(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN]))
):
    submissions = db.query(Submission).order_by(Submission.submitted_at.desc()).all()
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="submissions/teacher_list.html",
        context={
            "user": user,
            "submissions": submissions,
            "active_page": "teacher_dash"
        }
    )
