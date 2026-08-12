from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.dependencies import SESSION_COOKIE_NAME
from app.agents.a8_viva_composer import A8VivaComposerAgent
from app.agents.context import AgentContext
from app.agents.registry import AgentRegistry
from app.database.session import SessionLocal
from app.main import app, seed_demo_users
from app.models import LabRound, ProgramSubmission, ReportPage, Student, Submission, VivaSession
from app.services.a8_service import run_a8_viva_composer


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
            source_code="#include <stdio.h>\nint main() { int x = 0; return 0; }",
            filename="a8_test.c",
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


def test_a8_registry_and_dependencies():
    agent_cls = AgentRegistry.get_agent_class("A8_VivaComposer")
    assert agent_cls is not None
    assert agent_cls == A8VivaComposerAgent
    agent = agent_cls()
    assert agent.name == "A8_VivaComposer"
    assert "A1_StandardsAuditor" in agent.dependencies
    assert "A2_LogicAuditor" in agent.dependencies
    assert "A4_HonestyAuditor" in agent.dependencies
    assert "A5_ConceptProber" in agent.dependencies
    assert "A6_NoveltyAssessor" in agent.dependencies
    assert "A7_CapabilityClassifier" in agent.dependencies


def test_a8_viva_blueprint_stages_and_question_fields():
    agent = A8VivaComposerAgent()
    context = AgentContext(
        submission_id="sub-a8",
        c_sources={1: "#include <stdio.h>\nint main() { return 0; }"},
        previous_agent_outputs={
            "A1_StandardsAuditor": {"style_score": 85},
            "A2_LogicAuditor": {"logic_score": 80},
            "A4_HonestyAuditor": {"review_priority": "HIGH"},
            "A6_NoveltyAssessor": {"novelty_classification": "novel"},
            "A7_CapabilityClassifier": {"capability_band": "Pro"},
        },
    )

    result = agent.run(context)

    assert result.agent_name == "A8_VivaComposer"
    assert result.schema_valid is True
    data = result.structured_data

    assert data["total_duration_minutes"] == 6
    assert 8 <= data["total_questions"] <= 10
    assert len(data["stage1_recall"]) == 3
    assert len(data["stage2_twist"]) == 3
    assert len(data["stage3_transfer"]) == 2
    assert len(data["verification_questions"]) >= 1  # HIGH review priority triggers verification question

    for q in data["all_questions"]:
        assert "question_id" in q
        assert "stage" in q
        assert "question" in q and len(q["question"]) > 0
        assert "model_answer" in q and len(q["model_answer"]) > 0
        assert isinstance(q["must_contain"], list) and len(q["must_contain"]) > 0
        assert "follow_up" in q and len(q["follow_up"]) > 0
        assert "rescue_prompt" in q and len(q["rescue_prompt"]) > 0
        assert "concept" in q and len(q["concept"]) > 0
        assert "code_reference" in q and len(q["code_reference"]) > 0


def test_a8_service_execution_and_viva_session_creation():
    db = SessionLocal()
    try:
        sub = _build_submission(db)
        out_rec = run_a8_viva_composer(db, sub.id)
        assert out_rec.id is not None
        assert out_rec.schema_valid is True

        viva_sess = db.query(VivaSession).filter_by(submission_id=sub.id).first()
        assert viva_sess is not None
        assert viva_sess.status == "SCHEDULED"
        assert viva_sess.questions_json["total_duration_minutes"] == 6
        assert len(viva_sess.questions_json["all_questions"]) >= 8
    finally:
        db.close()
