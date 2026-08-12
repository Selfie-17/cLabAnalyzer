import os
import json
import threading
from typing import Optional, List
from datetime import datetime, timezone
from fastapi import APIRouter, Request, Depends, Form, File, UploadFile, HTTPException, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.database.session import get_db
from app.api.dependencies import require_roles, SESSION_COOKIE_NAME
from app.models.domain import (
    User, UserRole, TestRun, Submission, ProblemPack, LabRound, Student, Teacher, ClassGroup
)
from app.services.submission_service import validate_and_process_submission
from app.services.test_pipeline_runner import execute_test_pipeline_background, sanitize_trace_data

router = APIRouter(prefix="/test", tags=["AI Pipeline Test Console"])


@router.get("", response_class=HTMLResponse)
async def test_console_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    problem_packs = db.query(ProblemPack).order_by(ProblemPack.created_at.desc()).all()
    latest_runs = db.query(TestRun).order_by(TestRun.started_at.desc()).limit(10).all()

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="test/console.html",
        context={
            "user": user,
            "problem_packs": problem_packs,
            "latest_runs": latest_runs,
            "current_run": None,
            "provider": settings.MODEL_PROVIDER,
            "model": settings.GEMINI_MODEL,
            "active_page": "admin_test_console"
        }
    )


@router.post("/run")
async def start_test_pipeline_run(
    request: Request,
    problem_pack_id: Optional[str] = Form(None),
    program_1: Optional[UploadFile] = File(None),
    report_page_1: Optional[UploadFile] = File(None),
    deterministic_only: bool = Form(False),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    # Ensure a valid LabRound & Student record exists for test submission wrapper
    student = db.query(Student).first()
    if not student:
        raise HTTPException(status_code=400, detail="At least one Student profile must exist to run test submission pipeline.")

    if not problem_pack_id:
        pack = db.query(ProblemPack).order_by(ProblemPack.created_at.desc()).first()
        if not pack:
            raise HTTPException(
                status_code=400,
                detail="No Problem Pack available. Create and freeze a Problem Pack before running the evaluation pipeline."
            )
        problem_pack_id = pack.id
    else:
        pack = db.query(ProblemPack).filter_by(id=problem_pack_id).first()
        if not pack:
            raise HTTPException(
                status_code=400,
                detail="Selected Problem Pack was not found."
            )

    lab_round = db.query(LabRound).filter_by(problem_pack_id=problem_pack_id).first()
    if not lab_round:
        lab_round = db.query(LabRound).order_by(LabRound.created_at.desc()).first()

    if not lab_round:
        raise HTTPException(
            status_code=400,
            detail="No Lab Round available. A real Lab Round must be created before running evaluation pipeline."
        )

    c_files = []
    if program_1 and program_1.filename:
        c_files.append((1, program_1))

    if not c_files:
        raise HTTPException(status_code=400, detail="No C source program was provided.")

    report_files = []
    if report_page_1 and report_page_1.filename:
        report_files.append((1, report_page_1, 1))

    submission, summary = validate_and_process_submission(
        db=db,
        student_id=student.id,
        lab_round_id=lab_round.id,
        c_files=c_files,
        report_files=report_files
    )

    # Create TestRun record
    test_run = TestRun(
        title=f"Test Run — {pack.title}",
        status="RUNNING",
        started_at=datetime.now(timezone.utc),
        input_meta_json={
            "submission_id": submission.id,
            "problem_pack_id": problem_pack_id,
            "problem_pack_code": pack.code,
            "c_files_count": len(c_files),
            "report_pages_count": len(report_files),
            "deterministic_only": deterministic_only
        },
        stages_json={},
        trace_log="Initiating pipeline background execution..."
    )
    db.add(test_run)
    db.commit()
    db.refresh(test_run)

    # Trigger background thread execution
    t = threading.Thread(
        target=execute_test_pipeline_background,
        args=(test_run.id, submission.id, deterministic_only, False),
        daemon=True
    )
    t.start()

    return RedirectResponse(url=f"/test/run/{test_run.id}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/run/{test_run_id}/retry")
async def retry_test_pipeline_run(
    test_run_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    test_run = db.query(TestRun).filter_by(id=test_run_id).first()
    if not test_run:
        raise HTTPException(status_code=404, detail="Test Run record not found")

    submission_id = test_run.input_meta_json.get("submission_id")
    if not submission_id:
        raise HTTPException(status_code=400, detail="Submission ID missing in TestRun metadata.")

    test_run.status = "RUNNING"
    test_run.trace_log = (test_run.trace_log or "") + f"\n[{datetime.now(timezone.utc).isoformat()}] Retrying Gemini LLM pipeline stages..."
    db.commit()

    t = threading.Thread(
        target=execute_test_pipeline_background,
        args=(test_run.id, submission_id, False, True),
        daemon=True
    )
    t.start()

    return RedirectResponse(url=f"/test/run/{test_run.id}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/run/{test_run_id}", response_class=HTMLResponse)
async def get_test_run_detail(
    test_run_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    test_run = db.query(TestRun).filter_by(id=test_run_id).first()
    if not test_run:
        raise HTTPException(status_code=404, detail="Test Run record not found")

    problem_packs = db.query(ProblemPack).order_by(ProblemPack.created_at.desc()).all()
    latest_runs = db.query(TestRun).order_by(TestRun.started_at.desc()).limit(10).all()

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="test/console.html",
        context={
            "user": user,
            "problem_packs": problem_packs,
            "latest_runs": latest_runs,
            "current_run": test_run,
            "stages_json": test_run.stages_json or {},
            "provider": settings.MODEL_PROVIDER,
            "model": settings.GEMINI_MODEL,
            "active_page": "admin_test_console"
        }
    )


@router.get("/run/{test_run_id}/status", response_class=JSONResponse)
async def get_test_run_status(
    test_run_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    test_run = db.query(TestRun).filter_by(id=test_run_id).first()
    if not test_run:
        raise HTTPException(status_code=404, detail="Test Run record not found")

    return {
        "test_run_id": test_run.id,
        "status": test_run.status,
        "started_at": test_run.started_at.isoformat() if test_run.started_at else None,
        "completed_at": test_run.completed_at.isoformat() if test_run.completed_at else None,
        "stages": sanitize_trace_data(test_run.stages_json or {}),
        "trace_log": test_run.trace_log
    }


@router.get("/run/{test_run_id}/download-trace")
async def download_complete_trace_json(
    test_run_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    test_run = db.query(TestRun).filter_by(id=test_run_id).first()
    if not test_run:
        raise HTTPException(status_code=404, detail="Test Run record not found")

    payload = {
        "test_run_id": test_run.id,
        "title": test_run.title,
        "status": test_run.status,
        "provider": settings.MODEL_PROVIDER,
        "configured_model": settings.GEMINI_MODEL,
        "started_at": test_run.started_at.isoformat() if test_run.started_at else None,
        "completed_at": test_run.completed_at.isoformat() if test_run.completed_at else None,
        "input_metadata": test_run.input_meta_json,
        "pipeline_stages_trace": sanitize_trace_data(test_run.stages_json or {}),
        "final_evaluation": test_run.final_evaluation_json
    }

    content_str = json.dumps(payload, indent=2)
    return Response(
        content=content_str,
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename=complete_trace_{test_run_id}.json"}
    )


@router.get("/run/{test_run_id}/download-evaluation")
async def download_final_evaluation_json(
    test_run_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    test_run = db.query(TestRun).filter_by(id=test_run_id).first()
    if not test_run:
        raise HTTPException(status_code=404, detail="Test Run record not found")

    payload = sanitize_trace_data(test_run.final_evaluation_json or {"status": test_run.status})
    content_str = json.dumps(payload, indent=2)
    return Response(
        content=content_str,
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename=final_evaluation_{test_run_id}.json"}
    )


@router.get("/run/{test_run_id}/stage/{stage_key}/download")
async def download_stage_output(
    test_run_id: str,
    stage_key: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    test_run = db.query(TestRun).filter_by(id=test_run_id).first()
    if not test_run:
        raise HTTPException(status_code=404, detail="Test Run record not found")
    stage = (test_run.stages_json or {}).get(stage_key)
    if not stage:
        raise HTTPException(status_code=404, detail="Stage trace not found")
    # This endpoint deliberately exports the persisted actual stage output only.
    payload = sanitize_trace_data(stage.get("parsed_output"))
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename={stage_key}_actual_output_{test_run_id}.json"},
    )


@router.get("/run/{test_run_id}/download-log")
async def download_pipeline_log(
    test_run_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    test_run = db.query(TestRun).filter_by(id=test_run_id).first()
    if not test_run:
        raise HTTPException(status_code=404, detail="Test Run record not found")

    log_str = sanitize_trace_data(test_run.trace_log or "No log text recorded.")
    return Response(
        content=str(log_str),
        media_type="text/plain",
        headers={"Content-Disposition": f"attachment; filename=pipeline_log_{test_run_id}.txt"}
    )


@router.post("/clean-history")
async def clean_test_history(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN]))
):
    count = db.query(TestRun).delete(synchronize_session=False)
    db.commit()
    return RedirectResponse(url="/test", status_code=status.HTTP_303_SEE_OTHER)
