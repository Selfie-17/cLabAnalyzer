from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict

from sqlalchemy.orm import Session, selectinload

from app.agents.a9_student_report import A9StudentReportAgent
from app.agents.context import AgentContext
from app.models.domain import AgentOutput, AgentRun, LabRound, ProblemPackVersion, ProgramSubmission, Submission


def run_a9_student_report(db: Session, submission_id: str) -> AgentOutput:
    submission = db.query(Submission).options(
        selectinload(Submission.programs).selectinload(ProgramSubmission.static_analysis),
        selectinload(Submission.report_pages),
        selectinload(Submission.lab_round).selectinload(LabRound.problem_pack),
    ).filter_by(id=submission_id).first()
    if not submission:
        raise ValueError(f"Submission {submission_id} not found")

    previous_agent_outputs: Dict[str, Dict[str, Any]] = {}
    for agent_name in ["A1_StandardsAuditor", "A2_LogicAuditor", "A5_ConceptProber", "A7_CapabilityClassifier"]:
        agent_run = db.query(AgentRun).filter_by(submission_id=submission.id, agent_name=agent_name).first()
        if agent_run:
            output_row = db.query(AgentOutput).filter_by(agent_run_id=agent_run.id).first()
            if output_row and isinstance(output_row.output_json, dict):
                previous_agent_outputs[agent_name] = output_row.output_json

    s0_static_results: Dict[int, Dict[str, Any]] = {}
    c_sources: Dict[int, str] = {}
    for program in submission.programs:
        c_sources[program.program_number] = program.source_code
        if program.static_analysis and isinstance(program.static_analysis.static_json, dict):
            s0_static_results[program.program_number] = program.static_analysis.static_json

    problem_pack_payload: Dict[str, Any] = {}
    problem_pack = submission.lab_round.problem_pack if submission.lab_round else None
    if problem_pack:
        current_version = None
        if problem_pack.current_version_id:
            current_version = db.get(ProblemPackVersion, problem_pack.current_version_id)
        if not current_version:
            current_version = db.query(ProblemPackVersion).filter_by(problem_pack_id=problem_pack.id).order_by(ProblemPackVersion.version_number.desc()).first()
        if current_version and isinstance(current_version.payload_json, dict):
            problem_pack_payload = current_version.payload_json

    context = AgentContext(
        submission_id=submission.id,
        student_id=submission.student_id,
        lab_round_id=submission.lab_round_id,
        c_sources=c_sources,
        s0_static_results=s0_static_results,
        problem_pack_payload=problem_pack_payload,
        previous_agent_outputs=previous_agent_outputs,
        db=db,
    )

    agent = A9StudentReportAgent()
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


def approve_and_release_student_report(db: Session, submission_id: str) -> AgentOutput:
    agent_run = db.query(AgentRun).filter_by(
        submission_id=submission_id,
        agent_name="A9_StudentReport",
    ).first()
    if not agent_run:
        # Run A9 first if not yet created
        run_a9_student_report(db, submission_id)
        agent_run = db.query(AgentRun).filter_by(
            submission_id=submission_id,
            agent_name="A9_StudentReport",
        ).first()

    agent_output = db.query(AgentOutput).filter_by(agent_run_id=agent_run.id).first()
    if not agent_output:
        raise ValueError(f"AgentOutput for A9_StudentReport submission {submission_id} not found")

    output_data = dict(agent_output.output_json) if isinstance(agent_output.output_json, dict) else {}
    output_data["released"] = True
    output_data["notes"] = output_data.get("notes", []) + [
        f"Report approved and released to student by teacher at {datetime.now(timezone.utc).isoformat()}"
    ]

    agent_output.output_json = output_data
    db.commit()
    db.refresh(agent_output)
    return agent_output
