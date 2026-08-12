from typing import Optional
from fastapi import APIRouter, Request, Depends, Form, File, UploadFile, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.api.dependencies import require_roles
from app.models.domain import User, UserRole, Submission, LabRound, Student
from app.services.submission_service import validate_and_process_submission

router = APIRouter(prefix="/student/submissions", tags=["Student Submissions"])


@router.get("", response_class=HTMLResponse)
async def list_student_submissions(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.STUDENT]))
):
    student_id = user.student_profile.id if user.student_profile else None
    if not student_id:
        submissions = []
    else:
        submissions = db.query(Submission).filter_by(student_id=student_id).order_by(Submission.submitted_at.desc()).all()

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="submissions/student_list.html",
        context={
            "user": user,
            "submissions": submissions,
            "active_page": "student_subs"
        }
    )


@router.get("/new", response_class=HTMLResponse)
@router.get("/upload", response_class=HTMLResponse)
async def new_submission_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.STUDENT]))
):
    lab_rounds = db.query(LabRound).filter_by(status="ACTIVE").all()
    if not lab_rounds:
        lab_rounds = db.query(LabRound).all()

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="submissions/upload.html",
        context={
            "user": user,
            "lab_rounds": lab_rounds,
            "active_page": "student_upload"
        }
    )


@router.post("/new")
async def process_new_submission(
    request: Request,
    lab_round_id: str = Form(...),
    program_1: Optional[UploadFile] = File(None),
    program_2: Optional[UploadFile] = File(None),
    program_3: Optional[UploadFile] = File(None),
    report_page_1: Optional[UploadFile] = File(None),
    map_page_1: Optional[int] = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.STUDENT, UserRole.ADMIN]))
):
    student_id = user.student_profile.id if user.student_profile else None
    if not student_id:
        raise HTTPException(status_code=400, detail="Student profile required to submit lab work.")

    c_files = []
    if program_1 and program_1.filename:
        c_files.append((1, program_1))
    if program_2 and program_2.filename:
        c_files.append((2, program_2))
    if program_3 and program_3.filename:
        c_files.append((3, program_3))

    report_files = []
    if report_page_1 and report_page_1.filename:
        report_files.append((1, report_page_1, map_page_1))

    submission, summary = validate_and_process_submission(
        db, student_id, lab_round_id, c_files, report_files
    )

    return RedirectResponse(url=f"/student/submissions/{submission.id}", status_code=status.HTTP_303_SEE_OTHER)


from sqlalchemy.orm import selectinload

@router.get("/{submission_id}", response_class=HTMLResponse)
@router.get("/evaluation/{submission_id}", response_class=HTMLResponse)
async def get_submission_detail(
    submission_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.STUDENT, UserRole.TEACHER, UserRole.ADMIN]))
):
    submission = db.query(Submission).options(
        selectinload(Submission.programs),
        selectinload(Submission.report_pages),
        selectinload(Submission.student).selectinload(Student.user),
        selectinload(Submission.lab_round)
    ).filter_by(id=submission_id).first()

    if not submission:
        raise HTTPException(status_code=404, detail="Submission not found")

    if user.role == UserRole.STUDENT:
        if not submission.student or submission.student.user_id != user.id:
            raise HTTPException(status_code=403, detail="Access forbidden: You can only view your own submission evaluation.")

    from app.models.domain import AgentRun, AgentOutput
    from app.services.a1_service import run_a1_standards_audit
    from app.services.a2_service import run_a2_logic_audit
    from app.services.a3_service import run_a3_report_audit
    from app.services.a4_service import run_a4_honesty_audit
    from app.services.a5_service import run_a5_concept_prober
    from app.services.a6_service import run_a6_novelty_assessor

    is_teacher_view = user.role in {UserRole.TEACHER, UserRole.ADMIN}

    # Run audits if missing
    if submission.programs:
        a1_run = db.query(AgentRun).filter_by(submission_id=submission.id, agent_name="A1_StandardsAuditor").first()
        if not a1_run:
            try:
                run_a1_standards_audit(db, submission.id)
            except Exception:
                pass

        a2_run = db.query(AgentRun).filter_by(submission_id=submission.id, agent_name="A2_LogicAuditor").first()
        if not a2_run:
            try:
                run_a2_logic_audit(db, submission.id)
            except Exception:
                pass

        a3_run = db.query(AgentRun).filter_by(submission_id=submission.id, agent_name="A3_ReportAuditor").first()
        if not a3_run:
            try:
                run_a3_report_audit(db, submission.id)
            except Exception:
                pass

        if is_teacher_view:
            a4_run = db.query(AgentRun).filter_by(submission_id=submission.id, agent_name="A4_HonestyAuditor").first()
            if not a4_run:
                try:
                    run_a4_honesty_audit(db, submission.id)
                except Exception:
                    pass

            a5_run = db.query(AgentRun).filter_by(submission_id=submission.id, agent_name="A5_ConceptProber").first()
            if not a5_run:
                try:
                    run_a5_concept_prober(db, submission.id)
                except Exception:
                    pass

            a6_run = db.query(AgentRun).filter_by(submission_id=submission.id, agent_name="A6_NoveltyAssessor").first()
            if not a6_run:
                try:
                    run_a6_novelty_assessor(db, submission.id)
                except Exception:
                    pass

    # Re-query submission eagerly to ensure complete session freshness
    submission = db.query(Submission).options(
        selectinload(Submission.programs),
        selectinload(Submission.report_pages),
        selectinload(Submission.student).selectinload(Student.user),
        selectinload(Submission.lab_round)
    ).filter_by(id=submission_id).first()

    import json

    # Extract outputs safely
    a1_output = None
    a1_run = db.query(AgentRun).filter_by(submission_id=submission.id, agent_name="A1_StandardsAuditor").first()
    if a1_run:
        out1 = db.query(AgentOutput).filter_by(agent_run_id=a1_run.id).first()
        if out1:
            a1_output = json.loads(out1.output_json) if isinstance(out1.output_json, str) else out1.output_json

    a2_output = None
    a2_run = db.query(AgentRun).filter_by(submission_id=submission.id, agent_name="A2_LogicAuditor").first()
    if a2_run:
        out2 = db.query(AgentOutput).filter_by(agent_run_id=a2_run.id).first()
        if out2:
            a2_output = json.loads(out2.output_json) if isinstance(out2.output_json, str) else out2.output_json

    a3_output = None
    a3_run = db.query(AgentRun).filter_by(submission_id=submission.id, agent_name="A3_ReportAuditor").first()
    if a3_run:
        out3 = db.query(AgentOutput).filter_by(agent_run_id=a3_run.id).first()
        if out3:
            a3_output = json.loads(out3.output_json) if isinstance(out3.output_json, str) else out3.output_json

    a4_output = None
    if is_teacher_view:
        a4_run = db.query(AgentRun).filter_by(submission_id=submission.id, agent_name="A4_HonestyAuditor").first()
        if a4_run:
            out4 = db.query(AgentOutput).filter_by(agent_run_id=a4_run.id).first()
            if out4:
                a4_output = json.loads(out4.output_json) if isinstance(out4.output_json, str) else out4.output_json

    a5_output = None
    if is_teacher_view:
        a5_run = db.query(AgentRun).filter_by(submission_id=submission.id, agent_name="A5_ConceptProber").first()
        if a5_run:
            out5 = db.query(AgentOutput).filter_by(agent_run_id=a5_run.id).first()
            if out5:
                a5_output = json.loads(out5.output_json) if isinstance(out5.output_json, str) else out5.output_json

    a6_output = None
    if is_teacher_view:
        a6_run = db.query(AgentRun).filter_by(submission_id=submission.id, agent_name="A6_NoveltyAssessor").first()
        if a6_run:
            out6 = db.query(AgentOutput).filter_by(agent_run_id=a6_run.id).first()
            if out6:
                a6_output = json.loads(out6.output_json) if isinstance(out6.output_json, str) else out6.output_json

    templates = request.app.state.templates
    context = {
        "user": user,
        "sub": submission,
        "anomalies": [],
        "a1_output": a1_output,
        "a2_output": a2_output,
        "a3_output": a3_output,
        "a4_output": a4_output,
        "a5_output": a5_output,
        "a6_output": a6_output,
        "show_teacher_audits": is_teacher_view,
        "active_page": "student_subs"
    }
    return templates.TemplateResponse(
        request=request,
        name="submissions/detail.html",
        context=context
    )
