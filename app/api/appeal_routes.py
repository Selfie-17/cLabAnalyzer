from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import get_current_user, require_roles
from app.database.session import get_db
from app.models.domain import Appeal, Student, Submission, User, UserRole

router = APIRouter(prefix="", tags=["Student Appeals"])


# 1. Student Submit Appeal
@router.post("/student/appeal/{submission_id}")
async def submit_student_appeal(
    submission_id: str,
    reason: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.role != UserRole.STUDENT:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden: Only students can submit appeals")

    student = db.query(Student).filter_by(user_id=user.id).first()
    if not student:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found")

    submission = db.query(Submission).filter_by(id=submission_id, student_id=student.id).first()
    if not submission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found or unauthorized")

    appeal = db.query(Appeal).filter_by(submission_id=submission_id, student_id=student.id).first()
    if not appeal:
        appeal = Appeal(
            submission_id=submission_id,
            student_id=student.id,
            reason=reason,
            status="PENDING",
        )
        db.add(appeal)
    else:
        appeal.reason = reason
        appeal.status = "PENDING"

    db.commit()
    return RedirectResponse(url=f"/student/report/{submission_id}", status_code=status.HTTP_303_SEE_OTHER)


# 2. Teacher Appeal Queue View
@router.get("/teacher/appeals", response_class=HTMLResponse)
async def get_teacher_appeals_queue(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN, UserRole.COORDINATOR])),
):
    appeals = db.query(Appeal).options(
        selectinload(Appeal.submission),
        selectinload(Appeal.student).selectinload(Student.user),
    ).order_by(Appeal.created_at.desc()).all()

    pending_count = sum(1 for a in appeals if a.status == "PENDING")
    accepted_count = sum(1 for a in appeals if a.status == "ACCEPTED")
    rejected_count = sum(1 for a in appeals if a.status == "REJECTED")

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="teacher/appeals_list.html",
        context={
            "user": user,
            "appeals": appeals,
            "pending_count": pending_count,
            "accepted_count": accepted_count,
            "rejected_count": rejected_count,
        },
    )


# 3. Teacher Appeal Resolution
@router.post("/teacher/appeal/{appeal_id}/resolve")
async def resolve_student_appeal(
    appeal_id: str,
    status_choice: str = Form(..., alias="status"),
    resolution_notes: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN, UserRole.COORDINATOR])),
):
    appeal = db.query(Appeal).filter_by(id=appeal_id).first()
    if not appeal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appeal record not found")

    appeal.status = status_choice
    appeal.resolution_notes = resolution_notes
    db.commit()

    return RedirectResponse(url="/teacher/appeals", status_code=status.HTTP_303_SEE_OTHER)
