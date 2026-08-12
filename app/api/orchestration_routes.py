from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.database.session import get_db
from app.models.domain import Submission, User, UserRole
from app.services.evaluation_orchestrator import EvaluationOrchestrator

router = APIRouter(prefix="/teacher/submissions", tags=["Evaluation Orchestration"])


@router.post("/{submission_id}/evaluate", response_class=JSONResponse)
async def trigger_submission_evaluation(
    submission_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN])),
):
    submission = db.query(Submission).filter_by(id=submission_id).first()
    if not submission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found")

    orchestrator = EvaluationOrchestrator(db)
    result = orchestrator.run_pipeline(submission_id=submission_id, force_rerun=False)

    return JSONResponse(status_code=status.HTTP_200_OK, content=result)
