from datetime import datetime, timezone

from app.agents.a11_cross_class_comparator import A11CrossClassComparatorAgent
from app.agents.context import AgentContext
from app.agents.registry import AgentRegistry
from app.database.session import SessionLocal
from app.main import seed_demo_users
from app.models import CohortAnalytics, LabRound
from app.services.a11_service import run_a11_cross_class_comparator


def setup_module(module):
    seed_demo_users()


def test_a11_registry_and_dependencies():
    agent_cls = AgentRegistry.get_agent_class("A11_CrossClassComparator")
    assert agent_cls is not None
    assert agent_cls == A11CrossClassComparatorAgent
    agent = agent_cls()
    assert agent.name == "A11_CrossClassComparator"
    assert "A1_StandardsAuditor" in agent.dependencies
    assert "A2_LogicAuditor" in agent.dependencies
    assert "A7_CapabilityClassifier" in agent.dependencies
    assert "A10_ClassroomDiagnostician" in agent.dependencies


def test_a11_cohort_schema_three_actions_and_teacher_ranking_rule():
    db = SessionLocal()
    try:
        from app.models import Student, Submission
        student = db.query(Student).first()
        lr = db.query(LabRound).first()
        sub = Submission(student_id=student.id, lab_round_id=lr.id, submitted_at=datetime.now(timezone.utc), status="COMPLETED")
        db.add(sub)
        db.commit()

        agent = A11CrossClassComparatorAgent()
        context = AgentContext(
            submission_id="cohort_aggregate",
            lab_round_id=lr.id,
            db=db,
        )

        result = agent.run(context)

        assert result.agent_name == "A11_CrossClassComparator"
        assert result.schema_valid is True
        data = result.structured_data

        assert "cross_section_clusters" in data["similarity_patterns"]
        assert "Basic" in data["band_distribution"]

        # MUST CONTAIN EXACTLY THREE COORDINATOR ACTIONS
        assert len(data["coordinator_actions"]) == 3

        # CRITICAL RULE: Never rank teachers!
        forbidden_terms = ["teacher_rank", "teacher_ranking", "best_teacher", "worst_teacher", "teacher_comparison"]
        data_str = str(data).lower()
        for term in forbidden_terms:
            assert term not in data_str, f"Forbidden teacher ranking term '{term}' found in cohort analytics output!"
    finally:
        db.close()


def test_a11_service_execution_and_analytics_persistence():
    db = SessionLocal()
    try:
        from app.models import Student, Submission
        lr = db.query(LabRound).first()
        student = db.query(Student).first()
        sub = Submission(student_id=student.id, lab_round_id=lr.id, submitted_at=datetime.now(timezone.utc), status="COMPLETED")
        db.add(sub)
        db.commit()

        analytics = run_a11_cross_class_comparator(db, lab_round_id=lr.id)
        assert analytics.id is not None
        assert analytics.lab_round_id == lr.id
        assert "cohort_concept_health" in analytics.analytics_json
        assert len(analytics.analytics_json["coordinator_actions"]) == 3
    finally:
        db.close()
