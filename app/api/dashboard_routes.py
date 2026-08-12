from fastapi import APIRouter, Request, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.api.dependencies import require_roles
from app.models.domain import Submission, ProblemPack, Student, ClassGroup, User, UserRole
from app.config.settings import settings

router = APIRouter(tags=["Dashboards"])


@router.get("/student/dashboard", response_class=HTMLResponse)
async def student_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.STUDENT]))
):
    student_id = user.student_profile.id if user.student_profile else None
    if student_id:
        submissions = db.query(Submission).filter_by(student_id=student_id).order_by(Submission.submitted_at.desc()).all()
    else:
        submissions = []

    latest_sub = submissions[0] if submissions else None
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="student_dashboard.html",
        context={
            "user": user,
            "student": user.student_profile,
            "submissions": submissions,
            "sub_count": len(submissions),
            "latest_sub": latest_sub,
            "active_page": "student_dash"
        }
    )


@router.get("/teacher/dashboard", response_class=HTMLResponse)
async def teacher_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER]))
):
    student_count = db.query(Student).count()
    packs_count = db.query(ProblemPack).count()
    submissions_count = db.query(Submission).count()

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="teacher_dashboard.html",
        context={
            "user": user,
            "teacher": user.teacher_profile,
            "student_count": student_count,
            "packs_count": packs_count,
            "submissions_count": submissions_count,
            "active_page": "teacher_dash"
        }
    )


@router.get("/coordinator/dashboard", response_class=HTMLResponse)
async def coordinator_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.COORDINATOR]))
):
    class_count = db.query(ClassGroup).count()
    packs_count = db.query(ProblemPack).count()
    submissions_count = db.query(Submission).count()

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="coordinator_dashboard.html",
        context={
            "user": user,
            "coordinator": user.coordinator_profile,
            "class_count": class_count,
            "packs_count": packs_count,
            "submissions_count": submissions_count,
            "active_page": "coordinator_dash"
        }
    )


@router.get("/admin/dashboard", response_class=HTMLResponse)
async def admin_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    users_count = db.query(User).count()
    submissions_count = db.query(Submission).count()
    packs_count = db.query(ProblemPack).count()
    gemini_status = bool(settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.strip())

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="admin_dashboard.html",
        context={
            "user": user,
            "users_count": users_count,
            "submissions_count": submissions_count,
            "packs_count": packs_count,
            "gemini_status": gemini_status,
            "active_page": "admin_dash"
        }
    )
