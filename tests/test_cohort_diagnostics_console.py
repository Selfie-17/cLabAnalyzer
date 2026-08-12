from fastapi.testclient import TestClient

from app.api.dependencies import SESSION_COOKIE_NAME
from app.database.session import SessionLocal
from app.main import app, seed_demo_users
from app.models import LabRound
from app.services.a11_service import run_a11_cross_class_comparator


client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def _login(role_email: str):
    client.cookies.clear()
    res = client.post("/login", data={"email": role_email, "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)


def test_cohort_diagnostics_rendering_and_rule_enforcement():
    db = SessionLocal()
    try:
        lr = db.query(LabRound).first()
        lab_round_id = lr.id

        # Pre-seed submission and A11 analytics record
        from datetime import datetime, timezone
        from app.models import Student, Submission
        student = db.query(Student).first()
        sub = Submission(student_id=student.id, lab_round_id=lab_round_id, submitted_at=datetime.now(timezone.utc), status="COMPLETED")
        db.add(sub)
        db.commit()

        analytics_record = run_a11_cross_class_comparator(db, lab_round_id=lab_round_id)
        # Verify EXACTLY THREE coordinator actions in database record
        actions = analytics_record.analytics_json.get("coordinator_actions", [])
        assert len(actions) == 3, f"Expected exactly 3 coordinator actions, got {len(actions)}"
    finally:
        db.close()

    _login("coordinator@univ.edu")
    res = client.get(f"/coordinator/cohort-diagnostics/{lab_round_id}")
    assert res.status_code == 200

    # Verify all required visuals exist
    assert "Cohort Diagnostics Dashboard" in res.text
    assert "Broken Concept Alerts &amp; Local vs Global Issues" in res.text or "Broken Concept Alerts" in res.text
    assert "Capability Band Distribution" in res.text
    assert "Cohort Concept Health" in res.text
    assert "Cross-Section Similarity Patterns" in res.text
    assert "Poorly-Designed Problem Task Flags" in res.text
    assert "Problem Anomaly Flags" in res.text
    assert "Recommended Coordinator Actions" in res.text
    assert "Exactly 3 Action Items" in res.text

    # STRICT RULE: NEVER RANK TEACHERS
    forbidden_terms = ["teacher_rank", "teacher_ranking", "best_teacher", "worst_teacher", "teacher_comparison"]
    res_text_lower = res.text.lower()
    for term in forbidden_terms:
        assert term not in res_text_lower, f"Forbidden teacher ranking term '{term}' found in cohort diagnostics UI!"


def test_cohort_diagnostics_rbac():
    db = SessionLocal()
    try:
        lr = db.query(LabRound).first()
        lab_round_id = lr.id
    finally:
        db.close()

    client.cookies.clear()
    _login("student@univ.edu")

    res = client.get(f"/coordinator/cohort-diagnostics/{lab_round_id}")
    assert res.status_code in [303, 307, 403]
