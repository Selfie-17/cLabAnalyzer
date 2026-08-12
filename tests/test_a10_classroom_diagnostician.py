from datetime import datetime, timezone

from app.agents.a10_classroom_diagnostician import A10ClassroomDiagnosticianAgent
from app.agents.context import AgentContext
from app.agents.registry import AgentRegistry
from app.database.session import SessionLocal
from app.main import seed_demo_users
from app.models import ClassAnalytics, ClassGroup, LabRound, Student, Submission
from app.services.a10_service import run_a10_classroom_diagnostician


def setup_module(module):
    seed_demo_users()


def test_a10_registry_and_dependencies():
    agent_cls = AgentRegistry.get_agent_class("A10_ClassroomDiagnostician")
    assert agent_cls is not None
    assert agent_cls == A10ClassroomDiagnosticianAgent
    agent = agent_cls()
    assert agent.name == "A10_ClassroomDiagnostician"
    assert "A1_StandardsAuditor" in agent.dependencies
    assert "A2_LogicAuditor" in agent.dependencies
    assert "A7_CapabilityClassifier" in agent.dependencies


def test_a10_classroom_diagnostics_schema_and_teacher_ranking_rule():
    db = SessionLocal()
    try:
        student = db.query(Student).first()
        lr = db.query(LabRound).first()
        sub = Submission(student_id=student.id, lab_round_id=lr.id, submitted_at=datetime.now(timezone.utc), status="COMPLETED")
        db.add(sub)
        db.commit()

        agent = A10ClassroomDiagnosticianAgent()
        context = AgentContext(
            submission_id="class_aggregate",
            lab_round_id=lr.id,
            db=db,
        )

        result = agent.run(context)

        assert result.agent_name == "A10_ClassroomDiagnostician"
        assert result.schema_valid is True
        data = result.structured_data

        assert len(data["concept_health"]) >= 1
        assert "completion_percentage" in data["submission_completeness"]
        assert len(data["recommended_interventions"]) >= 1

        # CRITICAL RULE: Do not rank individual teachers!
        forbidden_terms = ["teacher_rank", "teacher_ranking", "best_teacher", "worst_teacher", "teacher_comparison"]
        data_str = str(data).lower()
        for term in forbidden_terms:
            assert term not in data_str, f"Forbidden teacher ranking term '{term}' found in classroom diagnostics output!"
    finally:
        db.close()


def test_a10_service_execution_and_analytics_persistence():
    db = SessionLocal()
    try:
        cg = db.query(ClassGroup).first()
        lr = db.query(LabRound).first()
        student = db.query(Student).first()
        sub = Submission(student_id=student.id, lab_round_id=lr.id, submitted_at=datetime.now(timezone.utc), status="COMPLETED")
        db.add(sub)
        db.commit()

        analytics = run_a10_classroom_diagnostician(db, class_id=cg.id, lab_round_id=lr.id)
        assert analytics.id is not None
        assert analytics.concept_health_json is not None
        assert analytics.class_id == cg.id
        assert analytics.lab_round_id == lr.id
        assert "concept_health" in analytics.concept_health_json
    finally:
        db.close()
