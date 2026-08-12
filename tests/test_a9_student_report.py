from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.dependencies import SESSION_COOKIE_NAME
from app.agents.a9_student_report import A9StudentReportAgent
from app.agents.context import AgentContext
from app.agents.registry import AgentRegistry
from app.database.session import SessionLocal
from app.main import app, seed_demo_users
from app.models import LabRound, ProgramSubmission, ReportPage, Student, Submission
from app.services.a9_service import approve_and_release_student_report, run_a9_student_report


client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def _build_submission(db):
    student = db.query(Student).first()
    lab_round = db.query(LabRound).first()

    sub = Submission(
        student_id=student.id,
        lab_round_id=lab_round.id,
        submitted_at=datetime.now(timezone.utc),
        status="QUEUED",
    )
    db.add(sub)
    db.commit()

    db.add(
        ProgramSubmission(
            submission_id=sub.id,
            program_number=1,
            source_code="#include <stdio.h>\nint main() { printf(\"hello\\n\"); return 0; }",
            filename="a9_test.c",
        )
    )
    db.add(
        ReportPage(
            submission_id=sub.id,
            page_number=1,
            image_path="page1.jpg",
            mapped_program_number=1,
        )
    )
    db.commit()
    return sub


def test_a9_registry_and_dependencies():
    agent_cls = AgentRegistry.get_agent_class("A9_StudentReport")
    assert agent_cls is not None
    assert agent_cls == A9StudentReportAgent
    agent = agent_cls()
    assert agent.name == "A9_StudentReport"
    assert "A1_StandardsAuditor" in agent.dependencies
    assert "A2_LogicAuditor" in agent.dependencies
    assert "A5_ConceptProber" in agent.dependencies
    assert "A7_CapabilityClassifier" in agent.dependencies


def test_a9_report_schema_improvements_and_privacy_filter():
    agent = A9StudentReportAgent()
    context = AgentContext(
        submission_id="sub-a9",
        c_sources={1: "#include <stdio.h>\nint main() { return 0; }"},
        previous_agent_outputs={
            "A1_StandardsAuditor": {"style_score": 85},
            "A2_LogicAuditor": {"logic_score": 80},
            "A5_ConceptProber": {"questions": []},
            "A7_CapabilityClassifier": {"capability_band": "Intermediate"},
        },
    )

    result = agent.run(context)

    assert result.agent_name == "A9_StudentReport"
    assert result.schema_valid is True
    data = result.structured_data

    assert data["released"] is False
    assert len(data["program_summary_table"]) >= 1
    assert len(data["what_worked"]) >= 1
    assert isinstance(data["strongest_work"], str) and len(data["strongest_work"]) > 0

    # MUST CONTAIN EXACTLY THREE IMPROVEMENTS
    assert len(data["improvements"]) == 3

    assert len(data["corrective_actions"]) >= 1
    assert len(data["line_references"]) >= 1

    # STRICT PRIVACY FILTERS: Internal/Teacher-only metrics must NEVER be present!
    sensitive_keys = ["honesty", "similarity", "capability_band", "review_priority", "ai_generated", "teacher_only"]
    data_keys_str = str(data).lower()
    for key in sensitive_keys:
        assert key not in data_keys_str, f"Forbidden sensitive key '{key}' found in student report output!"


def test_a9_service_and_teacher_release_gate():
    db = SessionLocal()
    try:
        sub = _build_submission(db)

        # Generate initial report (unreleased)
        out_initial = run_a9_student_report(db, sub.id)
        assert out_initial.output_json["released"] is False

        # Teacher approves and releases report
        out_released = approve_and_release_student_report(db, sub.id)
        assert out_released.output_json["released"] is True
    finally:
        db.close()
