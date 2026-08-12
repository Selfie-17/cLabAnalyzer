from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.database.session import get_db
from app.models.domain import ClassAnalytics, ClassGroup, LabRound, User, UserRole
from app.services.a10_service import run_a10_classroom_diagnostician

router = APIRouter(prefix="/teacher/class-diagnostics", tags=["Classroom Diagnostics"])


@router.get("/{class_id}", response_class=HTMLResponse)
async def get_classroom_diagnostics(
    class_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN, UserRole.COORDINATOR])),
):
    class_group = db.query(ClassGroup).filter_by(id=class_id).first()
    if not class_group:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class group not found")

    lab_round = db.query(LabRound).filter_by(class_id=class_id).first()
    lab_round_id = lab_round.id if lab_round else "demo-lab-round"

    class_analytics = db.query(ClassAnalytics).filter_by(class_id=class_id, lab_round_id=lab_round_id).first()
    if not class_analytics:
        class_analytics = run_a10_classroom_diagnostician(db, class_id=class_id, lab_round_id=lab_round_id)

    analytics_data = class_analytics.concept_health_json if isinstance(class_analytics.concept_health_json, dict) else {}

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="teacher/class_diagnostics.html",
        context={
            "user": user,
            "class_group": class_group,
            "analytics": analytics_data,
        },
    )
