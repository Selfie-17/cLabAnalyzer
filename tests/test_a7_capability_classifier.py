from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.dependencies import SESSION_COOKIE_NAME
from app.agents.a7_capability_classifier import A7CapabilityClassifierAgent
from app.agents.context import AgentContext
from app.agents.registry import AgentRegistry
from app.database.session import SessionLocal
from app.main import app, seed_demo_users
from app.models import LabRound, ProgramSubmission, ReportPage, Student, Submission
from app.services.a7_service import run_a7_capability_classifier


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
            source_code="#include <stdio.h>\nint main() { printf(\"hello world\\n\"); return 0; }",
            filename="a7_test.c",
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


def test_a7_registry_and_dependencies():
    agent_cls = AgentRegistry.get_agent_class("A7_CapabilityClassifier")
    assert agent_cls is not None

    assert agent_cls == A7CapabilityClassifierAgent
    agent = agent_cls()
    assert agent.name == "A7_CapabilityClassifier"
    assert "A1_StandardsAuditor" in agent.dependencies
    assert "A2_LogicAuditor" in agent.dependencies
    assert "A4_HonestyAuditor" in agent.dependencies
    assert "A6_NoveltyAssessor" in agent.dependencies


def test_a7_capability_basic_and_intermediate_bands():
    agent = A7CapabilityClassifierAgent()

    # Basic band test
    context_basic = AgentContext(
        submission_id="sub-a7-basic",
        c_sources={1: "int main(){}"},
        previous_agent_outputs={
            "A1_StandardsAuditor": {"style_score": 40},
            "A2_LogicAuditor": {"logic_score": 50},
            "A4_HonestyAuditor": {"review_priority": "LOW"},
            "A6_NoveltyAssessor": {"novelty_classification": "below_baseline"},
        },
    )
    res_basic = agent.run(context_basic)
    assert res_basic.schema_valid is True
    assert res_basic.structured_data["capability_band"] == "Basic"
    assert res_basic.structured_data["human_confirmation_required"] is False
    assert len(res_basic.structured_data["concept_gaps"]) > 0

    # Intermediate band test
    context_inter = AgentContext(
        submission_id="sub-a7-inter",
        c_sources={1: "int main(){}"},
        previous_agent_outputs={
            "A1_StandardsAuditor": {"style_score": 75},
            "A2_LogicAuditor": {"logic_score": 70},
            "A4_HonestyAuditor": {"review_priority": "LOW"},
            "A6_NoveltyAssessor": {"novelty_classification": "baseline"},
        },
    )
    res_inter = agent.run(context_inter)
    assert res_inter.schema_valid is True
    assert res_inter.structured_data["capability_band"] == "Intermediate"
    assert res_inter.structured_data["trajectory"] in ["Improving", "Stable"]


def test_a7_capability_pro_band_and_human_confirmation_rule():
    agent = A7CapabilityClassifierAgent()

    context_pro = AgentContext(
        submission_id="sub-a7-pro",
        c_sources={1: "#include <stdio.h>\nint main() { return 0; }"},
        previous_agent_outputs={
            "A1_StandardsAuditor": {"style_score": 92},
            "A2_LogicAuditor": {"logic_score": 90},
            "A4_HonestyAuditor": {"review_priority": "LOW"},
            "A6_NoveltyAssessor": {"novelty_classification": "baseline_plus"},
        },
    )
    res_pro = agent.run(context_pro)
    assert res_pro.schema_valid is True
    assert res_pro.structured_data["capability_band"] == "Pro"
    # CRITICAL RULE: Pro band classification requires human/teacher confirmation!
    assert res_pro.structured_data["human_confirmation_required"] is True
    assert "Obtain teacher confirmation for Pro capability band" in res_pro.structured_data["next_band_requirements"]


def test_a7_service_execution_and_persistence():
    db = SessionLocal()
    try:
        sub = _build_submission(db)
        out_rec = run_a7_capability_classifier(db, sub.id)
        assert out_rec.id is not None
        assert out_rec.schema_valid is True
        assert out_rec.output_json["capability_band"] in {"Basic", "Intermediate", "Pro"}
        assert "trajectory" in out_rec.output_json
        assert "strongest_program" in out_rec.output_json
        assert "weakest_program" in out_rec.output_json
    finally:
        db.close()
