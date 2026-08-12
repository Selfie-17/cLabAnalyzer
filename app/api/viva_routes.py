from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import require_roles
from app.database.session import get_db
from app.models.domain import Student, Submission, Teacher, User, UserRole, VivaSession

from app.services.examiner_record_service import save_examiner_record

router = APIRouter(prefix="", tags=["Viva Examiner"])


@router.get("/student/viva/{submission_id}", response_class=HTMLResponse)
@router.get("/teacher/viva/{submission_id}", response_class=HTMLResponse)
async def view_viva_sheet_page(
    submission_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.STUDENT, UserRole.TEACHER, UserRole.ADMIN])),
):
    submission = db.query(Submission).filter_by(id=submission_id).first()
    if not submission:
        raise HTTPException(status_code=404, detail="Submission not found")

    if user.role == UserRole.STUDENT:
        if not submission.student or submission.student.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden: You can only view your own viva sheet.")

    viva_session = db.query(VivaSession).filter_by(submission_id=submission_id).first()
    student_name = submission.student.user.full_name if submission and submission.student and submission.student.user else "Student"

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="viva/examiner.html",
        context={
            "user": user,
            "viva_session": viva_session,
            "student_name": student_name,
            "submission_id": submission_id,
            "active_page": "student_viva" if user.role == UserRole.STUDENT else "teacher_viva",
        },
    )


@router.get("/teacher/viva/{viva_session_id}/conduct", response_class=HTMLResponse)
async def conduct_viva_session_page(
    viva_session_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN])),
):
    viva_session = db.query(VivaSession).filter_by(id=viva_session_id).first()
    if not viva_session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Viva session not found")

    submission = db.query(Submission).options(
        selectinload(Submission.student).selectinload(Student.user)
    ).filter_by(id=viva_session.submission_id).first()

    student_name = submission.student.user.full_name if submission and submission.student and submission.student.user else "Student"


    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="viva/examiner.html",
        context={
            "user": user,
            "viva_session": viva_session,
            "student_name": student_name,
            "active_page": "teacher_dash",
        },
    )


@router.post("/teacher/viva/{viva_session_id}/examiner-record")
async def submit_examiner_record(
    viva_session_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN])),
):
    viva_session = db.query(VivaSession).filter_by(id=viva_session_id).first()
    if not viva_session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Viva session not found")

    teacher = db.query(Teacher).filter_by(user_id=user.id).first()
    if not teacher:
        # Fallback for Admin or unlinked user
        teacher = db.query(Teacher).first()

    form_data = await request.form()
    question_evaluations = {}
    for key, val in form_data.items():
        if key.startswith("eval_"):
            q_id = key.replace("eval_", "")
            question_evaluations[q_id] = str(val)

    confirmed_band = str(form_data.get("confirmed_band", "Intermediate"))
    authorship_resolved = str(form_data.get("authorship_resolved", "true")).lower() == "true"
    model_band_agreed = str(form_data.get("model_band_agreed", "true")).lower() == "true"
    notes = form_data.get("notes")

    save_examiner_record(
        db=db,
        viva_session_id=viva_session_id,
        teacher_id=teacher.id,
        question_evaluations=question_evaluations,
        confirmed_band=confirmed_band,
        authorship_resolved=authorship_resolved,
        model_band_agreed=model_band_agreed,
        notes=str(notes) if notes else None,
    )

    return RedirectResponse(
        url=f"/teacher/submissions/{viva_session.submission_id}",
        status_code=status.HTTP_303_SEE_OTHER,
    )
