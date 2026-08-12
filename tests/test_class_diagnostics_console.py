from fastapi.testclient import TestClient

from app.api.dependencies import SESSION_COOKIE_NAME
from app.database.session import SessionLocal
from app.main import app, seed_demo_users
from app.models import ClassGroup, LabRound
from app.services.a10_service import run_a10_classroom_diagnostician


client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def _login(role_email: str):
    client.cookies.clear()
    res = client.post("/login", data={"email": role_email, "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)


def test_classroom_diagnostics_rendering_and_rule_enforcement():
    db = SessionLocal()
    try:
        cg = db.query(ClassGroup).first()
        lr = db.query(LabRound).filter_by(class_id=cg.id).first()
        class_id = cg.id
        lab_round_id = lr.id if lr else "demo-lab-round"

        # Pre-seed submission and A10 diagnostics record
        from datetime import datetime, timezone
        from app.models import Student, Submission
        student = db.query(Student).first()
        sub = Submission(student_id=student.id, lab_round_id=lab_round_id, submitted_at=datetime.now(timezone.utc), status="COMPLETED")
        db.add(sub)
        db.commit()

        run_a10_classroom_diagnostician(db, class_id=class_id, lab_round_id=lab_round_id)
    finally:
        db.close()

    _login("teacher@univ.edu")
    res = client.get(f"/teacher/class-diagnostics/{class_id}")
    assert res.status_code == 200

    # Verify all required visuals exist
    assert "Classroom Diagnostics Dashboard" in res.text
    assert "Concept Mastery Heatmap" in res.text
    assert "Completeness Metrics" in res.text
    assert "Pitfall Distribution" in res.text
    assert "Weak Concepts Needing Review" in res.text
    assert "At-Risk Student Roster" in res.text
    assert "Recommended Instructional Interventions" in res.text
    assert "Weekly Concept Health Trends" in res.text

    # STRICT RULE: NEVER RANK INDIVIDUAL TEACHERS
    forbidden_terms = ["teacher_rank", "teacher_ranking", "best_teacher", "worst_teacher", "teacher_comparison"]
    res_text_lower = res.text.lower()
    for term in forbidden_terms:
        assert term not in res_text_lower, f"Forbidden teacher ranking term '{term}' found in class diagnostics UI!"


def test_classroom_diagnostics_rbac():
    db = SessionLocal()
    try:
        cg = db.query(ClassGroup).first()
        class_id = cg.id
    finally:
        db.close()

    client.cookies.clear()
    _login("student@univ.edu")

    res = client.get(f"/teacher/class-diagnostics/{class_id}")
    assert res.status_code in [303, 307, 403]
