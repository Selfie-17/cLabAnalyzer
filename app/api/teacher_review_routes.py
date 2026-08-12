from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import require_roles
from app.database.session import get_db
from app.models.domain import AgentRun, ProgramSubmission, Student, Submission, Teacher, User, UserRole

from app.services.review_service import process_teacher_review_action

router = APIRouter(prefix="/teacher/review", tags=["Teacher Review Console"])


@router.get("", response_class=HTMLResponse)
async def list_pending_reviews(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN])),
):
    pending_submissions = db.query(Submission).options(
        selectinload(Submission.student).selectinload(Student.user),
        selectinload(Submission.lab_round),
    ).filter(
        Submission.status.in_(["HUMAN_REVIEW", "QUARANTINED", "FAILED", "QUEUED", "PROCESSING"])
    ).order_by(Submission.submitted_at.desc()).all()


    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="teacher/review_list.html",
        context={
            "user": user,
            "pending_submissions": pending_submissions,
        },
    )


@router.get("/{submission_id}", response_class=HTMLResponse)
async def get_review_detail(
    submission_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN])),
):
    submission = db.query(Submission).options(
        selectinload(Submission.student),
        selectinload(Submission.lab_round),
        selectinload(Submission.programs).selectinload(ProgramSubmission.static_analysis),
        selectinload(Submission.report_pages),
    ).filter_by(id=submission_id).first()

    if not submission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found")

    agent_runs = db.query(AgentRun).options(selectinload(AgentRun.outputs)).filter_by(submission_id=submission_id).all()

    student_name = "Unknown Student"
    if submission.student and hasattr(submission.student, "user") and submission.student.user:
        student_name = submission.student.user.full_name

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="teacher/review_detail.html",
        context={
            "user": user,
            "submission": submission,
            "student_name": student_name,
            "agent_runs": agent_runs,
        },
    )


@router.post("/{submission_id}/action")
async def execute_review_action(
    submission_id: str,
    action: str = Form(...),
    target_field: str = Form(None),
    original_value: str = Form(None),
    override_value: str = Form(None),
    reason: str = Form(None),
    comment: str = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN])),
):
    teacher = db.query(Teacher).filter_by(user_id=user.id).first()
    teacher_id = teacher.id if teacher else "demo-teacher-id"

    process_teacher_review_action(
        db=db,
        submission_id=submission_id,
        teacher_id=teacher_id,
        action=action,
        target_field=target_field,
        original_value=original_value,
        override_value=override_value,
        reason=reason,
        comment=comment,
    )

    return RedirectResponse(url=f"/teacher/review/{submission_id}", status_code=status.HTTP_303_SEE_OTHER)
