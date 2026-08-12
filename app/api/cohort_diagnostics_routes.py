from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.database.session import get_db
from app.models.domain import CohortAnalytics, LabRound, User, UserRole
from app.services.a11_service import run_a11_cross_class_comparator

router = APIRouter(prefix="/coordinator/cohort-diagnostics", tags=["Cohort Diagnostics"])


@router.get("/{lab_round_id}", response_class=HTMLResponse)
async def get_cohort_diagnostics(
    lab_round_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.COORDINATOR, UserRole.ADMIN])),
):
    lab_round = db.query(LabRound).filter_by(id=lab_round_id).first()
    if not lab_round:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lab round not found")

    cohort_analytics = db.query(CohortAnalytics).filter_by(lab_round_id=lab_round_id).first()
    if not cohort_analytics:
        cohort_analytics = run_a11_cross_class_comparator(db, lab_round_id=lab_round_id)

    analytics_data = cohort_analytics.analytics_json if isinstance(cohort_analytics.analytics_json, dict) else {}

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="coordinator/cohort_diagnostics.html",
        context={
            "user": user,
            "lab_round": lab_round,
            "analytics": analytics_data,
        },
    )
