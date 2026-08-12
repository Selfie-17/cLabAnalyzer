from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.models.domain import AgentOutput, AgentRun, ProgramSubmission, Student, Submission, User, UserRole

router = APIRouter(prefix="/student/report", tags=["Student Report Console"])

FORBIDDEN_INTERNAL_KEYS = {
    "honesty",
    "similarity",
    "capability_band",
    "review_priority",
    "ai indicators",
    "teacher-only evidence",
    "teacher_evidence",
    "internal_metrics",
}


def sanitize_student_report_data(data: dict) -> dict:
    """Strictly sanitize output schema to ensure no internal evaluation metrics reach student output context."""
    if not isinstance(data, dict):
        return {}

    sanitized = {}
    for key, value in data.items():
        if key.lower().strip() in FORBIDDEN_INTERNAL_KEYS:
            continue
        sanitized[key] = value
    return sanitized


@router.get("/{submission_id}", response_class=HTMLResponse)
async def get_student_report(
    submission_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    submission = db.query(Submission).options(
        selectinload(Submission.student).selectinload(Student.user),
        selectinload(Submission.lab_round),
        selectinload(Submission.programs).selectinload(ProgramSubmission.static_analysis),
    ).filter_by(id=submission_id).first()

    if not submission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found")

    # RBAC: Student can only view their own submission
    if user.role == UserRole.STUDENT:
        student = db.query(Student).filter_by(user_id=user.id).first()
        if not student or submission.student_id != student.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden: You can only view your own lab report")

    a9_run = db.query(AgentRun).filter_by(submission_id=submission_id, agent_name="A9_StudentReport").first()
    report_data = None

    if a9_run:
        a9_output = db.query(AgentOutput).filter_by(agent_run_id=a9_run.id).first()
        if a9_output and isinstance(a9_output.output_json, dict):
            raw_data = a9_output.output_json
            report_data = sanitize_student_report_data(raw_data)

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="student/report.html",
        context={
            "user": user,
            "submission": submission,
            "report_data": report_data,
        },
    )
