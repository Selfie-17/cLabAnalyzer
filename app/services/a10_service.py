from __future__ import annotations

from typing import Any, Dict
from sqlalchemy.orm import Session

from app.agents.a10_classroom_diagnostician import A10ClassroomDiagnosticianAgent
from app.agents.context import AgentContext
from app.models.domain import ClassAnalytics, ClassGroup, LabRound


def run_a10_classroom_diagnostician(db: Session, class_id: str, lab_round_id: str) -> ClassAnalytics:
    class_group = db.query(ClassGroup).filter_by(id=class_id).first()
    if not class_group:
        # Fallback if unlinked ID passed
        class_group = db.query(ClassGroup).first()
        class_id = class_group.id if class_group else class_id

    lab_round = db.query(LabRound).filter_by(id=lab_round_id).first()
    if not lab_round:
        lab_round = db.query(LabRound).first()
        lab_round_id = lab_round.id if lab_round else lab_round_id

    context = AgentContext(
        submission_id="class_aggregate",
        lab_round_id=lab_round_id,
        db=db,
    )

    agent = A10ClassroomDiagnosticianAgent()
    result = agent.run(context)

    analytics = db.query(ClassAnalytics).filter_by(
        class_id=class_id,
        lab_round_id=lab_round_id,
    ).first()

    if not analytics:
        analytics = ClassAnalytics(
            class_id=class_id,
            lab_round_id=lab_round_id,
            concept_health_json=result.structured_data,
        )
        db.add(analytics)
    else:
        analytics.concept_health_json = result.structured_data

    db.commit()
    db.refresh(analytics)
    return analytics
