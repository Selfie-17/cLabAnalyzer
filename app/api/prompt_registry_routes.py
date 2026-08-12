from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.database.session import get_db
from app.models.domain import CalibrationRun, PromptVersion, User, UserRole
from app.services.prompt_registry_service import register_prompt_version, run_model_calibration

router = APIRouter(prefix="", tags=["Prompt Registry & Calibration"])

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


@router.get("/admin/prompts", response_class=HTMLResponse)
async def get_prompt_registry(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN])),
):
    prompts = db.query(PromptVersion).order_by(PromptVersion.created_at.desc()).all()
    latest_calib = db.query(CalibrationRun).order_by(CalibrationRun.created_at.desc()).first()

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="admin/prompts.html",
        context={
            "user": user,
            "prompts": prompts,
            "latest_calibration": latest_calib,
            "agents_list": AGENTS_LIST,
        },
    )


@router.post("/admin/prompts")
async def create_prompt_version(
    agent_name: str = Form(...),
    version_tag: str = Form("v1.0.0"),
    prompt_text: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN])),
):
    register_prompt_version(
        db=db,
        agent_name=agent_name,
        prompt_text=prompt_text,
        version_tag=version_tag,
    )
    return RedirectResponse(url="/admin/prompts", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/admin/calibration/run")
async def trigger_calibration(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.ADMIN])),
):
    run_model_calibration(db)
    return RedirectResponse(url="/admin/prompts", status_code=status.HTTP_303_SEE_OTHER)
