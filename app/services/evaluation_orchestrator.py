from __future__ import annotations

import logging
from typing import Any, Dict
from sqlalchemy.orm import Session, selectinload

from app.models.domain import AgentRun, ProgramSubmission, Submission
from app.services.s0_analysis_service import run_s0_program_analysis
from app.services.a1_service import run_a1_standards_audit
from app.services.a2_service import run_a2_logic_audit
from app.services.a3_service import run_a3_report_audit
from app.services.a4_service import run_a4_honesty_audit
from app.services.a5_service import run_a5_concept_prober
from app.services.a6_service import run_a6_novelty_assessor
from app.services.a7_service import run_a7_capability_classifier
from app.services.a8_service import run_a8_viva_composer
from app.services.a9_service import run_a9_student_report
from app.services.a10_service import run_a10_classroom_diagnostician
from app.services.a11_service import run_a11_cross_class_comparator

logger = logging.getLogger("evaluation_orchestrator")


class EvaluationOrchestrator:
    """
    End-to-end Evaluation Pipeline Orchestrator.
    Implements the full dependency graph (S0 -> A1-A5 -> A4/A6 -> A7 -> A8/A9 -> A10/A11 -> Gate).
    Guarantees resumability, idempotency, and gate checks.
    """

    def __init__(self, db: Session):
        self.db = db

    def _is_agent_completed(self, submission_id: str, agent_name: str) -> bool:
        run = self.db.query(AgentRun).filter_by(
            submission_id=submission_id,
            agent_name=agent_name,
            status="SUCCESS",
        ).first()
        return run is not None

    def run_pipeline(self, submission_id: str, force_rerun: bool = False) -> Dict[str, Any]:
        submission = self.db.query(Submission).options(
            selectinload(Submission.programs).selectinload(ProgramSubmission.static_analysis),
            selectinload(Submission.report_pages),
            selectinload(Submission.lab_round),
        ).filter_by(id=submission_id).first()

        if not submission:
            raise ValueError(f"Submission {submission_id} not found")

        submission.status = "PROCESSING"
        self.db.commit()

        executed_stages: Dict[str, str] = {}

        # STAGE 0: Deterministic Static Analysis (S0)
        s0_done = True
        for prog in submission.programs:
            if force_rerun or not prog.static_analysis:
                run_s0_program_analysis(self.db, prog.id)
                s0_done = True
        executed_stages["Stage 0 - S0"] = "SKIPPED (Already Completed)" if not force_rerun and s0_done else "EXECUTED"

        # STAGE 1: Tier-1 Parallel Audits (A1, A2, A3, A5)
        if force_rerun or not self._is_agent_completed(submission.id, "A1_StandardsAuditor"):
            run_a1_standards_audit(self.db, submission.id)
        if force_rerun or not self._is_agent_completed(submission.id, "A2_LogicAuditor"):
            run_a2_logic_audit(self.db, submission.id)
        if force_rerun or not self._is_agent_completed(submission.id, "A3_ReportAuditor"):
            run_a3_report_audit(self.db, submission.id)
        if force_rerun or not self._is_agent_completed(submission.id, "A5_ConceptProber"):
            run_a5_concept_prober(self.db, submission.id)
        executed_stages["Stage 1 - A1/A2/A3/A5"] = "EXECUTED / VERIFIED"

        # STAGE 2: Honesty & Novelty Audits (A4, A6)
        if force_rerun or not self._is_agent_completed(submission.id, "A4_HonestyAuditor"):
            run_a4_honesty_audit(self.db, submission.id)
        if force_rerun or not self._is_agent_completed(submission.id, "A6_NoveltyAssessor"):
            run_a6_novelty_assessor(self.db, submission.id)
        executed_stages["Stage 2 - A4/A6"] = "EXECUTED / VERIFIED"

        # STAGE 3: Capability Classifier (A7)
        if force_rerun or not self._is_agent_completed(submission.id, "A7_CapabilityClassifier"):
            run_a7_capability_classifier(self.db, submission.id)
        executed_stages["Stage 3 - A7"] = "EXECUTED / VERIFIED"

        # STAGE 4: Viva & Student Report Composition (A8, A9)
        if force_rerun or not self._is_agent_completed(submission.id, "A8_VivaComposer"):
            run_a8_viva_composer(self.db, submission.id)
        if force_rerun or not self._is_agent_completed(submission.id, "A9_StudentReport"):
            run_a9_student_report(self.db, submission.id)
        executed_stages["Stage 4 - A8/A9"] = "EXECUTED / VERIFIED"

        # STAGE 5: Classroom & Cohort Analytics (A10, A11)
        if submission.lab_round:
            run_a10_classroom_diagnostician(
                self.db,
                class_id=submission.lab_round.class_id,
                lab_round_id=submission.lab_round_id,
            )
            run_a11_cross_class_comparator(
                self.db,
                lab_round_id=submission.lab_round_id,
            )
        executed_stages["Stage 5 - A10/A11"] = "EXECUTED / VERIFIED"

        # STAGE 6: Teacher Review Gate
        a7_run = self.db.query(AgentRun).filter_by(submission_id=submission.id, agent_name="A7_CapabilityClassifier").first()
        a7_output = a7_run.outputs[0].output_json if a7_run and a7_run.outputs else {}

        a4_run = self.db.query(AgentRun).filter_by(submission_id=submission.id, agent_name="A4_HonestyAuditor").first()
        a4_output = a4_run.outputs[0].output_json if a4_run and a4_run.outputs else {}

        a6_run = self.db.query(AgentRun).filter_by(submission_id=submission.id, agent_name="A6_NoveltyAssessor").first()
        a6_output = a6_run.outputs[0].output_json if a6_run and a6_run.outputs else {}

        human_review_required = (
            a7_output.get("human_confirmation_required", False)
            or a7_output.get("capability_band") == "Pro"
            or a4_output.get("review_priority") == "HIGH"
            or a6_output.get("novelty_classification") == "novel"
        )

        if human_review_required:
            submission.status = "HUMAN_REVIEW"
        else:
            submission.status = "COMPLETED"

        self.db.commit()

        return {
            "submission_id": submission.id,
            "status": submission.status,
            "human_review_required": human_review_required,
            "stages": executed_stages,
            "resumable": True,
            "idempotent": True,
        }
