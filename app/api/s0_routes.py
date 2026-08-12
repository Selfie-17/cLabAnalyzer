from fastapi import APIRouter, Request, Depends, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.api.dependencies import require_roles
from app.models.domain import User, UserRole, ProgramSubmission, StaticAnalysis
from app.services.s0_analysis_service import run_s0_program_analysis

router = APIRouter(prefix="/teacher/program", tags=["S0 Static Analysis"])


@router.post("/{program_sub_id}/analyze")
async def trigger_s0_analysis(
    program_sub_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN]))
):
    try:
        run_s0_program_analysis(db, program_sub_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    return RedirectResponse(
        url=f"/teacher/program/{program_sub_id}/static-analysis",
        status_code=status.HTTP_303_SEE_OTHER
    )


@router.get("/{program_sub_id}/static-analysis", response_class=HTMLResponse)
async def get_static_analysis_report(
    program_sub_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN]))
):
    prog_sub = db.get(ProgramSubmission, program_sub_id)
    if not prog_sub:
        raise HTTPException(status_code=404, detail="Program submission not found")

    static_analysis = db.query(StaticAnalysis).filter_by(program_submission_id=prog_sub.id).first()
    if not static_analysis:
        # Auto-run if not yet analyzed
        static_analysis = run_s0_program_analysis(db, prog_sub.id)

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="analysis/static_report.html",
        context={
            "user": user,
            "prog_sub": prog_sub,
            "static_analysis": static_analysis,
            "static_data": static_analysis.static_json,
            "active_page": "teacher_dash"
        }
    )
