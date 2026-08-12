from typing import Optional
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.database.session import get_db
from app.models.domain import User, UserRole
from app.services.audit_service import get_audit_trail

router = APIRouter(prefix="/admin/audit-log", tags=["Audit Log Explorer"])

AGENTS_LIST = [
    "A1_StandardsAuditor",
    "A2_LogicAuditor",
    "A3_ReportAuditor",
    "A4_HonestyAuditor",
    "A5_ConceptProber",
    "A6_NoveltyAssessor",
    "A7_CapabilityClassifier",
    "A8_VivaComposer",
    "A9_StudentReport",
    "A10_ClassroomDiagnostician",
    "A11_CrossClassComparator",
]


@router.get("", response_class=HTMLResponse)
async def get_audit_log_explorer(
    request: Request,
    agent_name: Optional[str] = None,
    student_id: Optional[str] = None,
    teacher_id: Optional[str] = None,
    event_type: Optional[str] = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN])),
):
    audit_data = get_audit_trail(
        db=db,
        agent_name=agent_name,
        student_id=student_id,
        teacher_id=teacher_id,
        event_type=event_type,
    )

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="admin/audit_log.html",
        context={
            "user": user,
            "entries": audit_data["entries"],
            "total_events": audit_data["total_events"],
            "total_tokens": audit_data["total_tokens"],
            "total_cost": audit_data["total_cost"],
            "agents_list": AGENTS_LIST,
            "selected_agent": agent_name,
            "selected_student": student_id,
            "selected_teacher": teacher_id,
            "selected_event_type": event_type,
        },
    )
