from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.dependencies import SESSION_COOKIE_NAME
from app.database.session import SessionLocal
from app.main import app, seed_demo_users
from app.models import AgentRun, LabRound, Student, Submission, Teacher, TeacherOverride, User, UserRole


client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def _login(role_email: str):
    client.cookies.clear()
    res = client.post("/login", data={"email": role_email, "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)


def _seed_audit_records(db):
    sub = db.query(Submission).first()
    if not sub:
        student = db.query(Student).first()
        lab_round = db.query(LabRound).first()
        sub = Submission(
            student_id=student.id,
            lab_round_id=lab_round.id,
            submitted_at=datetime.now(timezone.utc),
            status="HUMAN_REVIEW",
        )
        db.add(sub)
        db.commit()

    teacher = db.query(Teacher).first()
    now = datetime.now(timezone.utc)

    run = AgentRun(
        submission_id=sub.id,
        agent_name="A1_StandardsAuditor",
        status="COMPLETED",
        started_at=now,
        completed_at=now,
    )
    db.add(run)
    db.commit()

    override = TeacherOverride(
        submission_id=sub.id,
        teacher_id=teacher.id,
        target_field="final_score",
        original_value="80",
        override_value="95",
        reason="Adjusted grade after student viva explanation.",
    )
    db.add(override)
    db.commit()
    return sub, run, override


def test_audit_log_rendering_and_filtering():
    db = SessionLocal()
    try:
        sub, run, override = _seed_audit_records(db)
    finally:
        db.close()

    _login("admin@univ.edu")

    # 1. Base Audit Log Request
    res = client.get("/admin/audit-log")
    assert res.status_code == 200
    assert "System Audit Trail &amp; Log Explorer" in res.text or "System Audit Trail" in res.text
    assert "Total Audit Events" in res.text
    assert "Total Tokens Consumed" in res.text
    assert "Est. LLM Cost" in res.text
    assert "Audit Telemetry Log Stream" in res.text

    # 2. Filter by Agent
    res_agent = client.get("/admin/audit-log?agent_name=A1_StandardsAuditor")
    assert res_agent.status_code == 200
    assert "A1_StandardsAuditor" in res_agent.text

    # 3. Filter by Event Type (TEACHER_ACTION)
    res_type = client.get("/admin/audit-log?event_type=TEACHER_ACTION")
    assert res_type.status_code == 200
    assert "TEACHER ACTION" in res_type.text
    assert "final_score" in res_type.text

    # 4. Override Diff View Verification
    assert "View Diff" in res_type.text
    assert "Justification: Adjusted grade after student viva explanation." in res_type.text


def test_audit_log_rbac():
    client.cookies.clear()
    _login("student@univ.edu")

    res = client.get("/admin/audit-log")
    assert res.status_code in [303, 307, 403]
