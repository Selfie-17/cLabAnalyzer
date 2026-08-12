from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.dependencies import SESSION_COOKIE_NAME
from app.database.session import SessionLocal
from app.main import app, seed_demo_users
from app.models import Appeal, LabRound, Student, Submission, User, UserRole


client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def _login(role_email: str):
    client.cookies.clear()
    res = client.post("/login", data={"email": role_email, "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)


def _create_test_submission(db):
    student = db.query(Student).first()
    lab_round = db.query(LabRound).first()
    sub = Submission(
        student_id=student.id,
        lab_round_id=lab_round.id,
        submitted_at=datetime.now(timezone.utc),
        status="COMPLETED",
    )
    db.add(sub)
    db.commit()
    return sub, student


def test_student_appeal_submission_and_teacher_resolution():
    db = SessionLocal()
    try:
        sub, student = _create_test_submission(db)
        sub_id = sub.id
    finally:
        db.close()

    # 1. Student submits appeal
    _login("student@univ.edu")
    res_sub = client.post(
        f"/student/appeal/{sub_id}",
        data={"reason": "My style feedback deducted points unfairly for comments."},
    )
    assert res_sub.status_code == 303

    # Verify appeal created in DB
    db = SessionLocal()
    try:
        appeal = db.query(Appeal).filter_by(submission_id=sub_id).first()
        assert appeal is not None
        assert appeal.reason == "My style feedback deducted points unfairly for comments."
        assert appeal.status == "PENDING"
        appeal_id = appeal.id
    finally:
        db.close()

    # 2. Teacher views appeals queue
    _login("teacher@univ.edu")
    res_queue = client.get("/teacher/appeals")
    assert res_queue.status_code == 200
    assert "Student Appeals Management Queue" in res_queue.text
    assert "My style feedback deducted points unfairly for comments." in res_queue.text

    # 3. Teacher resolves appeal (ACCEPT)
    res_res = client.post(
        f"/teacher/appeal/{appeal_id}/resolve",
        data={"status": "ACCEPTED", "resolution_notes": "Reviewed comments, 5 points restored."},
    )
    assert res_res.status_code == 303

    # Verify appeal resolved in DB
    db = SessionLocal()
    try:
        resolved = db.query(Appeal).filter_by(id=appeal_id).first()
        assert resolved.status == "ACCEPTED"
        assert resolved.resolution_notes == "Reviewed comments, 5 points restored."
    finally:
        db.close()


def test_appeal_rbac_protection():
    client.cookies.clear()
    _login("teacher@univ.edu")

    # Teacher attempting to submit student appeal
    res = client.post("/student/appeal/dummy-id", data={"reason": "Invalid test"})
    assert res.status_code == 403

    client.cookies.clear()
    _login("student@univ.edu")

    # Student attempting to access teacher appeal queue
    res_queue = client.get("/teacher/appeals")
    assert res_queue.status_code in [303, 307, 403]
