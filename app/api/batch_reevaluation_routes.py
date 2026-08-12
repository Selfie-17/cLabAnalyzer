from typing import Optional
from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.database.session import get_db
from app.models.domain import User, UserRole
from app.services.batch_reevaluation_service import BatchReevaluationService

router = APIRouter(prefix="/admin", tags=["Batch Re-Evaluation Pipeline"])


@router.post("/batch-reevaluate")
async def trigger_batch_reevaluation(
    lab_round_id: Optional[str] = Form(None),
    version_tag: str = Form("v2.0-reeval"),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN])),
):
    job_id = BatchReevaluationService.create_batch_job(
        db=db,
        lab_round_id=lab_round_id if lab_round_id else None,
        version_tag=version_tag,
    )
    return RedirectResponse(url=f"/admin/batch-jobs/{job_id}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/jobs", response_class=HTMLResponse)
@router.get("/batch-jobs/{job_id}", response_class=HTMLResponse)
async def get_batch_job_status(
    request: Request,
    job_id: Optional[str] = None,
    user: User = Depends(require_roles([UserRole.ADMIN])),
):
    jobs_list = BatchReevaluationService.get_all_jobs()
    job_info = BatchReevaluationService.get_job_status(job_id) if job_id else (jobs_list[0] if jobs_list else None)

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="admin/batch_jobs.html",
        context={
            "user": user,
            "job": job_info,
            "jobs_list": jobs_list,
            "active_page": "admin_jobs"
        },
    )
