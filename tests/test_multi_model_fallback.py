from datetime import datetime, timezone

from app.database.session import SessionLocal
from app.main import seed_demo_users
from app.models import AgentRun, LabRound, Student, Submission
from app.services.llm_provider_adapter import MultiModelProviderAdapter


def setup_module(module):
    seed_demo_users()


def test_primary_provider_success():
    res = MultiModelProviderAdapter.generate_with_fallback("Write a C binary search function")
    assert res["status"] == "SUCCESS"
    assert res["provider"] == "gemini-1.5-pro"
    assert res["role"] == "Primary"
    assert res["cost"] > 0
    assert len(res["fallbacks_triggered"]) == 0


def test_automatic_failover_hierarchy():
    # 1. Primary fails -> Failover to Claude 3.5 Sonnet
    res_f1 = MultiModelProviderAdapter.generate_with_fallback(
        prompt="Audit C code standards",
        mock_failures=["gemini-1.5-pro"],
    )
    assert res_f1["status"] == "SUCCESS"
    assert res_f1["provider"] == "claude-3-5-sonnet"
    assert res_f1["role"] == "Fallback 1"
    assert len(res_f1["fallbacks_triggered"]) == 1
    assert res_f1["fallbacks_triggered"][0]["failed_provider"] == "gemini-1.5-pro"

    # 2. Primary and Fallback 1 fail -> Failover to GPT-4o
    res_f2 = MultiModelProviderAdapter.generate_with_fallback(
        prompt="Check honesty plag",
        mock_failures=["gemini-1.5-pro", "claude-3-5-sonnet"],
    )
    assert res_f2["status"] == "SUCCESS"
    assert res_f2["provider"] == "gpt-4o"
    assert res_f2["role"] == "Fallback 2"
    assert len(res_f2["fallbacks_triggered"]) == 2

    # 3. All providers fail -> Return FAILED
    res_all_fail = MultiModelProviderAdapter.generate_with_fallback(
        prompt="Test fail",
        mock_failures=["gemini-1.5-pro", "claude-3-5-sonnet", "gpt-4o"],
    )
    assert res_all_fail["status"] == "FAILED"
    assert len(res_all_fail["fallbacks_triggered"]) == 3


def test_cost_calculation_and_budget_cap_alerts():
    # 1. Cost calculation
    cost_gemini = MultiModelProviderAdapter.calculate_cost("gemini-1.5-pro", 1000, 1000)
    assert cost_gemini == 0.00625  # (1*0.00125) + (1*0.005)

    # 2. Budget cap check
    db = SessionLocal()
    try:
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

        # Normal budget check
        status_normal = MultiModelProviderAdapter.check_and_track_lab_round_budget(
            db, submission_id=sub.id, additional_cost=0.05, budget_cap=50.0
        )
        assert status_normal["budget_exceeded"] is False
        assert status_normal["alert"] is None

        # Exceeded budget check
        status_exceeded = MultiModelProviderAdapter.check_and_track_lab_round_budget(
            db, submission_id=sub.id, additional_cost=55.0, budget_cap=50.0
        )
        assert status_exceeded["budget_exceeded"] is True
        assert "CRITICAL COST ALERT" in status_exceeded["alert"]
    finally:
        db.close()
