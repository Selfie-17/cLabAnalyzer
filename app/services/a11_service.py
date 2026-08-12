from __future__ import annotations

from typing import Any, Dict
from sqlalchemy.orm import Session

from app.agents.a11_cross_class_comparator import A11CrossClassComparatorAgent
from app.agents.context import AgentContext
from app.models.domain import CohortAnalytics, LabRound


def run_a11_cross_class_comparator(db: Session, lab_round_id: str) -> CohortAnalytics:
    lab_round = db.query(LabRound).filter_by(id=lab_round_id).first()
    if not lab_round:
        lab_round = db.query(LabRound).first()
        lab_round_id = lab_round.id if lab_round else lab_round_id

    context = AgentContext(
        submission_id="cohort_aggregate",
        lab_round_id=lab_round_id,
        db=db,
    )

    agent = A11CrossClassComparatorAgent()
    result = agent.run(context)

    analytics = db.query(CohortAnalytics).filter_by(lab_round_id=lab_round_id).first()

    if not analytics:
        analytics = CohortAnalytics(
            lab_round_id=lab_round_id,
            analytics_json=result.structured_data,
        )
        db.add(analytics)
    else:
        analytics.analytics_json = result.structured_data

    db.commit()
    db.refresh(analytics)
    return analytics
