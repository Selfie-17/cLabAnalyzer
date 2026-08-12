from datetime import datetime, timezone
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session

from app.models.domain import Submission, AgentRun, AgentOutput
from app.agents.context import AgentContext
from app.agents.a1_standards_auditor import A1StandardsAuditorAgent


def run_a1_standards_audit(db: Session, submission_id: str) -> AgentOutput:
    submission = db.get(Submission, submission_id)
    if not submission:
        raise ValueError(f"Submission {submission_id} not found")

    c_sources = {}
    s0_results = {}

    for prog in submission.programs:
        c_sources[prog.program_number] = prog.source_code
        if prog.static_analysis:
            s0_results[prog.program_number] = prog.static_analysis.static_json

    context = AgentContext(
        submission_id=submission.id,
        student_id=submission.student_id,
        lab_round_id=submission.lab_round_id,
        c_sources=c_sources,
        s0_static_results=s0_results,
        db=db
    )

    agent = A1StandardsAuditorAgent()
    result = agent.run(context)

    now = datetime.now(timezone.utc)

    # Check for existing AgentRun
    agent_run = db.query(AgentRun).filter_by(
        submission_id=submission.id,
        agent_name=result.agent_name
    ).first()

    if not agent_run:
        agent_run = AgentRun(
            submission_id=submission.id,
            agent_name=result.agent_name,
            status="SUCCESS" if result.schema_valid else "QUARANTINED",
            started_at=now,
            completed_at=now
        )
        db.add(agent_run)
        db.commit()
        db.refresh(agent_run)
    else:
        agent_run.status = "SUCCESS" if result.schema_valid else "QUARANTINED"
        agent_run.completed_at = now
        db.commit()

    # Check for existing AgentOutput
    agent_output = db.query(AgentOutput).filter_by(agent_run_id=agent_run.id).first()
    if not agent_output:
        agent_output = AgentOutput(
            agent_run_id=agent_run.id,
            output_json=result.structured_data,
            schema_valid=result.schema_valid
        )
        db.add(agent_output)
    else:
        agent_output.output_json = result.structured_data
        agent_output.schema_valid = result.schema_valid

    db.commit()
    db.refresh(agent_output)

    return agent_output
