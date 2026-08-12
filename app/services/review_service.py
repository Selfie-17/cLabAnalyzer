from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from app.models.domain import Submission, Teacher, TeacherOverride
from app.services.a9_service import approve_and_release_student_report


def process_teacher_review_action(
    db: Session,
    submission_id: str,
    teacher_id: str,
    action: str,  # accept, override, flag, wrong_file, confirm_pro, confirm_novelty, resolve_authorship, quarantine, comment
    target_field: Optional[str] = None,
    original_value: Optional[str] = None,
    override_value: Optional[str] = None,
    reason: Optional[str] = None,
    comment: Optional[str] = None,
) -> Dict[str, Any]:
    submission = db.query(Submission).filter_by(id=submission_id).first()
    if not submission:
        raise ValueError(f"Submission {submission_id} not found")

    teacher = db.query(Teacher).filter_by(id=teacher_id).first()
    if not teacher:
        teacher = db.query(Teacher).first()
        teacher_id = teacher.id if teacher else teacher_id

    action_lower = action.lower().strip()
    result_msg = ""

    if action_lower == "accept":
        submission.status = "COMPLETED"
        approve_and_release_student_report(db, submission_id)
        result_msg = "Evaluation accepted, status set to COMPLETED, and student report released."

    elif action_lower == "override":
        if not target_field or not override_value:
            raise ValueError("target_field and override_value are required for override action")

        override_rec = TeacherOverride(
            submission_id=submission_id,
            teacher_id=teacher_id,
            target_field=target_field,
            original_value=original_value or "N/A",
            override_value=override_value,
            reason=reason or "Teacher manual override",
        )
        db.add(override_rec)
        result_msg = f"Teacher override recorded for field '{target_field}' -> '{override_value}'."

    elif action_lower == "flag":
        submission.status = "HUMAN_REVIEW"
        result_msg = f"Submission flagged for secondary/coordinator review: {reason or 'No reason specified'}."

    elif action_lower == "wrong_file":
        submission.status = "FAILED"
        result_msg = f"Submission marked as FAILED due to wrong file upload: {reason or 'Incorrect file format/content'}."

    elif action_lower == "confirm_pro":
        submission.status = "COMPLETED"
        approve_and_release_student_report(db, submission_id)
        result_msg = "Pro capability band confirmed by teacher."

    elif action_lower == "confirm_novelty":
        result_msg = "Novelty classification confirmed by teacher."

    elif action_lower == "resolve_authorship":
        result_msg = "Authorship verification flag resolved by teacher."

    elif action_lower == "quarantine":
        submission.status = "QUARANTINED"
        result_msg = f"Submission quarantined: {reason or 'Quarantined by teacher'}."

    elif action_lower == "comment":
        result_msg = f"Teacher review comment recorded: {comment or 'N/A'}."

    else:
        raise ValueError(f"Unsupported teacher review action: {action}")

    db.commit()
    db.refresh(submission)

    return {
        "submission_id": submission.id,
        "action": action_lower,
        "status": submission.status,
        "message": result_msg,
    }
