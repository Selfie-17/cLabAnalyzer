from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.models.domain import Submission, StudentAggregate, ClassAnalytics, CohortAnalytics
from app.tasks.celery_app import celery_app
from app.services.s0_analysis_service import run_s0_program_analysis
from app.services.a3_service import run_a3_report_audit
from app.services.a1_service import run_a1_standards_audit
from app.services.a2_service import run_a2_logic_audit
from app.services.a4_service import run_a4_honesty_audit
from app.services.a5_service import run_a5_concept_prober
from app.services.a6_service import run_a6_novelty_assessor
from app.services.a7_service import run_a7_capability_classifier
from app.services.a8_service import run_a8_viva_composer
from app.services.a9_service import run_a9_student_report
from app.services.a10_service import run_a10_classroom_diagnostician
from app.services.a11_service import run_a11_cross_class_comparator
from app.services.evaluation_orchestrator import EvaluationOrchestrator

logger = logging.getLogger("evaluation_tasks")


AGENT_SERVICE_MAP = {
    "A1_StandardsAuditor": run_a1_standards_audit,
    "A2_LogicAuditor": run_a2_logic_audit,
    "A3_ReportAuditor": run_a3_report_audit,
    "A4_HonestyAuditor": run_a4_honesty_audit,
    "A5_ConceptProber": run_a5_concept_prober,
    "A6_NoveltyAssessor": run_a6_novelty_assessor,
    "A7_CapabilityClassifier": run_a7_capability_classifier,
    "A8_VivaComposer": run_a8_viva_composer,
    "A9_StudentReport": run_a9_student_report,
}


@celery_app.task(name="tasks.run_s0")
def run_s0(submission_id: str) -> Dict[str, Any]:
    db: Session = SessionLocal()
    try:
        submission = db.query(Submission).filter_by(id=submission_id).first()
        if not submission:
            return {"status": "failed", "submission_id": submission_id, "error": "Submission not found"}

        submission.status = "PROCESSING"
        db.commit()

        results = []
        for prog in submission.programs:
            res = run_s0_program_analysis(db, prog.id)
            results.append({"program_id": prog.id, "score": res.score, "compilation_status": res.compilation_status})

        submission.status = "COMPLETED"
        db.commit()

        return {
            "status": "completed",
            "submission_id": submission_id,
            "programs_analyzed": len(results),
            "results": results,
        }
    except Exception as e:
        db.rollback()
        logger.error(f"Error in run_s0: {e}")
        return {"status": "failed", "submission_id": submission_id, "error": str(e)}
    finally:
        db.close()


@celery_app.task(name="tasks.run_ocr")
def run_ocr(submission_id: str) -> Dict[str, Any]:
    db: Session = SessionLocal()
    try:
        submission = db.query(Submission).filter_by(id=submission_id).first()
        if not submission:
            return {"status": "failed", "submission_id": submission_id, "error": "Submission not found"}

        submission.status = "PROCESSING"
        db.commit()

        ocr_output = run_a3_report_audit(db, submission_id)
        confidence = float(ocr_output.output_json.get("confidence", 1.0)) if isinstance(ocr_output.output_json, dict) else 1.0
        low_confidence = confidence < 0.75

        status_flag = "quarantined" if low_confidence else "completed"
        submission.status = "QUARANTINED" if low_confidence else "COMPLETED"
        db.commit()

        return {
            "status": status_flag,
            "submission_id": submission_id,
            "low_confidence": low_confidence,
            "confidence": confidence,
            "schema_valid": ocr_output.schema_valid,
            "ocr_result": ocr_output.output_json,
        }

    except Exception as e:
        db.rollback()
        logger.error(f"Error in run_ocr: {e}")
        return {"status": "failed", "submission_id": submission_id, "error": str(e)}
    finally:
        db.close()



@celery_app.task(name="tasks.run_agent")
def run_agent(submission_id: str, agent_name: str) -> Dict[str, Any]:
    db: Session = SessionLocal()
    try:
        service_func = AGENT_SERVICE_MAP.get(agent_name)
        if not service_func:
            return {"status": "failed", "submission_id": submission_id, "agent_name": agent_name, "error": "Unknown agent name"}

        output = service_func(db, submission_id)
        return {
            "status": "completed" if output.schema_valid else "quarantined",
            "submission_id": submission_id,
            "agent_name": agent_name,
            "schema_valid": output.schema_valid,
        }
    except Exception as e:
        db.rollback()
        logger.error(f"Error running agent {agent_name}: {e}")
        return {"status": "failed", "submission_id": submission_id, "agent_name": agent_name, "error": str(e)}
    finally:
        db.close()


@celery_app.task(name="tasks.run_student_aggregation")
def run_student_aggregation(student_id: str, lab_round_id: str) -> Dict[str, Any]:
    db: Session = SessionLocal()
    try:
        submissions = db.query(Submission).filter_by(student_id=student_id, lab_round_id=lab_round_id).all()
        agg = db.query(StudentAggregate).filter_by(student_id=student_id, lab_round_id=lab_round_id).first()

        metrics_json = {
            "total_submissions": len(submissions),
            "completed_count": sum(1 for s in submissions if s.status == "COMPLETED"),
            "quarantined_count": sum(1 for s in submissions if s.status == "QUARANTINED"),
        }

        if not agg:
            agg = StudentAggregate(
                student_id=student_id,
                lab_round_id=lab_round_id,
                metrics_json=metrics_json,
            )
            db.add(agg)
        else:
            agg.metrics_json = metrics_json

        db.commit()
        return {"status": "completed", "student_id": student_id, "lab_round_id": lab_round_id, "metrics": metrics_json}
    except Exception as e:
        db.rollback()
        return {"status": "failed", "student_id": student_id, "lab_round_id": lab_round_id, "error": str(e)}
    finally:
        db.close()


@celery_app.task(name="tasks.run_class_aggregation")
def run_class_aggregation(class_id: str, lab_round_id: str) -> Dict[str, Any]:
    db: Session = SessionLocal()
    try:
        analytics = run_a10_classroom_diagnostician(db, class_id=class_id, lab_round_id=lab_round_id)
        return {
            "status": "completed",
            "class_id": class_id,
            "lab_round_id": lab_round_id,
            "analytics_id": analytics.id,
        }
    except Exception as e:
        db.rollback()
        return {"status": "failed", "class_id": class_id, "lab_round_id": lab_round_id, "error": str(e)}
    finally:
        db.close()


@celery_app.task(name="tasks.run_cohort_aggregation")
def run_cohort_aggregation(lab_round_id: str) -> Dict[str, Any]:
    db: Session = SessionLocal()
    try:
        analytics = run_a11_cross_class_comparator(db, lab_round_id=lab_round_id)
        return {
            "status": "completed",
            "lab_round_id": lab_round_id,
            "analytics_id": analytics.id,
        }
    except Exception as e:
        db.rollback()
        return {"status": "failed", "lab_round_id": lab_round_id, "error": str(e)}
    finally:
        db.close()


@celery_app.task(name="tasks.run_batch")
def run_batch(submission_ids: List[str]) -> Dict[str, Any]:
    db: Session = SessionLocal()
    try:
        orchestrator = EvaluationOrchestrator(db)
        batch_results = {}
        for sub_id in submission_ids:
            res = orchestrator.run_pipeline(sub_id)
            batch_results[sub_id] = res["status"]

        return {
            "status": "completed",
            "total_batch_size": len(submission_ids),
            "results": batch_results,
        }
    except Exception as e:
        db.rollback()
        return {"status": "failed", "submission_ids": submission_ids, "error": str(e)}
    finally:
        db.close()
