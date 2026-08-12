from fastapi import APIRouter, Request, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.api.dependencies import require_roles
from app.models.domain import User, UserRole, ClassGroup, Submission, ProblemPack

router = APIRouter(prefix="/coordinator", tags=["Coordinator Extra Views"])


@router.get("/class-comparison", response_class=HTMLResponse)
async def class_comparison_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.COORDINATOR]))
):
    class_groups = db.query(ClassGroup).all()
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="coordinator/class_comparison.html",
        context={
            "user": user,
            "class_groups": class_groups,
            "active_page": "class_comparison"
        }
    )


@router.get("/concept-health", response_class=HTMLResponse)
async def concept_health_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.COORDINATOR]))
):
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="coordinator/concept_health.html",
        context={
            "user": user,
            "active_page": "concept_health"
        }
    )


@router.get("/problem-quality", response_class=HTMLResponse)
async def problem_quality_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.COORDINATOR]))
):
    problem_packs = db.query(ProblemPack).all()
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="coordinator/problem_quality.html",
        context={
            "user": user,
            "problem_packs": problem_packs,
            "active_page": "problem_quality"
        }
    )


@router.get("/similarity-clusters", response_class=HTMLResponse)
async def similarity_clusters_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.COORDINATOR]))
):
    submissions_count = db.query(Submission).count()
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="coordinator/similarity_clusters.html",
        context={
            "user": user,
            "submissions_count": submissions_count,
            "active_page": "similarity_clusters"
        }
    )


@router.get("/reports", response_class=HTMLResponse)
async def coordinator_reports_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.COORDINATOR]))
):
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="coordinator/reports.html",
        context={
            "user": user,
            "active_page": "coordinator_reports"
        }
    )
