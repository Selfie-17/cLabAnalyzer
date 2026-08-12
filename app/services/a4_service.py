from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict

from sqlalchemy.orm import Session, selectinload

from app.agents.a4_honesty_auditor import A4HonestyAuditorAgent
from app.agents.context import AgentContext
from app.models.domain import AgentOutput, AgentRun, ProgramSubmission, Submission


def run_a4_honesty_audit(db: Session, submission_id: str) -> AgentOutput:
    submission = db.query(Submission).options(
        selectinload(Submission.programs).selectinload(ProgramSubmission.static_analysis),
        selectinload(Submission.report_pages),
    ).filter_by(id=submission_id).first()
    if not submission:
        raise ValueError(f"Submission {submission_id} not found")

    previous_agent_outputs: Dict[str, Dict[str, Any]] = {}
    for agent_name in ["A1_StandardsAuditor", "A2_LogicAuditor", "A3_ReportAuditor"]:
        agent_run = db.query(AgentRun).filter_by(submission_id=submission.id, agent_name=agent_name).first()
        if agent_run:
            output_row = db.query(AgentOutput).filter_by(agent_run_id=agent_run.id).first()
            if output_row:
                previous_agent_outputs[agent_name] = output_row.output_json if isinstance(output_row.output_json, dict) else {}

    s0_static_results: Dict[int, Dict[str, Any]] = {}
    c_sources: Dict[int, str] = {}
    for program in submission.programs:
        c_sources[program.program_number] = program.source_code
        if program.static_analysis and isinstance(program.static_analysis.static_json, dict):
            s0_static_results[program.program_number] = program.static_analysis.static_json

    context = AgentContext(
        submission_id=submission.id,
        student_id=submission.student_id,
        lab_round_id=submission.lab_round_id,
        c_sources=c_sources,
        s0_static_results=s0_static_results,
        previous_agent_outputs=previous_agent_outputs,
        db=db,
    )

    agent = A4HonestyAuditorAgent()
    result = agent.run(context)

    now = datetime.now(timezone.utc)

    agent_run = db.query(AgentRun).filter_by(
        submission_id=submission.id,
        agent_name=result.agent_name,
    ).first()

    if not agent_run:
        agent_run = AgentRun(
            submission_id=submission.id,
            agent_name=result.agent_name,
            status="SUCCESS" if result.schema_valid else "QUARANTINED",
            started_at=now,
            completed_at=now,
        )
        db.add(agent_run)
        db.commit()
        db.refresh(agent_run)
    else:
        agent_run.status = "SUCCESS" if result.schema_valid else "QUARANTINED"
        agent_run.completed_at = now
        db.commit()

    agent_output = db.query(AgentOutput).filter_by(agent_run_id=agent_run.id).first()
    if not agent_output:
        agent_output = AgentOutput(
            agent_run_id=agent_run.id,
            output_json=result.structured_data,
            schema_valid=result.schema_valid,
        )
        db.add(agent_output)
    else:
        agent_output.output_json = result.structured_data
        agent_output.schema_valid = result.schema_valid

    db.commit()
    db.refresh(agent_output)
    return agent_output
