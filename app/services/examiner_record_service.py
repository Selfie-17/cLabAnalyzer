from __future__ import annotations

from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from app.models.domain import ExaminerRecord, Teacher, VivaSession


def save_examiner_record(
    db: Session,
    viva_session_id: str,
    teacher_id: str,
    question_evaluations: Dict[str, str],  # {"Q1": "CORRECT", "Q2": "INCORRECT", ...}
    confirmed_band: str,
    authorship_resolved: bool,
    model_band_agreed: bool,
    notes: Optional[str] = None,
) -> ExaminerRecord:
    viva_session = db.query(VivaSession).filter_by(id=viva_session_id).first()
    if not viva_session:
        raise ValueError(f"VivaSession {viva_session_id} not found")

    teacher = db.query(Teacher).filter_by(id=teacher_id).first()
    if not teacher:
        raise ValueError(f"Teacher {teacher_id} not found")

    # Compute score percentage
    total_q = len(question_evaluations)
    correct_q = sum(1 for status in question_evaluations.values() if status.upper() == "CORRECT")
    score_percentage = (correct_q / total_q * 100.0) if total_q > 0 else 0.0

    stage_evaluations_json = {
        "question_evaluations": question_evaluations,
        "confirmed_band": confirmed_band,
        "authorship_resolved": authorship_resolved,
        "model_band_agreed": model_band_agreed,
        "correct_count": correct_q,
        "total_count": total_q,
        "score_percentage": round(score_percentage, 1),
    }

    examiner_record = db.query(ExaminerRecord).filter_by(
        viva_session_id=viva_session_id,
        teacher_id=teacher_id,
    ).first()

    if not examiner_record:
        examiner_record = ExaminerRecord(
            viva_session_id=viva_session_id,
            teacher_id=teacher_id,
            stage_evaluations_json=stage_evaluations_json,
            notes=notes,
        )
        db.add(examiner_record)
    else:
        examiner_record.stage_evaluations_json = stage_evaluations_json
        examiner_record.notes = notes

    # Update viva session status & score
    viva_session.status = "COMPLETED"
    viva_session.score = round(score_percentage, 1)

    db.commit()
    db.refresh(examiner_record)
    return examiner_record
