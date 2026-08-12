from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.dependencies import SESSION_COOKIE_NAME
from app.database.session import SessionLocal
from app.main import app, seed_demo_users
from app.models import LabRound, Student, Submission, Teacher, TeacherOverride


client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def _login(role_email: str):
    client.cookies.clear()
    res = client.post("/login", data={"email": role_email, "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)


def _build_submission(db, status="HUMAN_REVIEW"):
    student = db.query(Student).first()
    lab_round = db.query(LabRound).first()

    sub = Submission(
        student_id=student.id,
        lab_round_id=lab_round.id,
        submitted_at=datetime.now(timezone.utc),
        status=status,
    )
    db.add(sub)
    db.commit()
    return sub


def test_teacher_review_list_and_detail_routes():
    db = SessionLocal()
    try:
        sub = _build_submission(db, status="HUMAN_REVIEW")
        sub_id = sub.id
    finally:
        db.close()

    _login("teacher@univ.edu")

    # GET /teacher/review
    res = client.get("/teacher/review")
    assert res.status_code == 200
    assert "Teacher Review Console" in res.text

    # GET /teacher/review/{id}
    res_detail = client.get(f"/teacher/review/{sub_id}")
    assert res_detail.status_code == 200
    assert "Teacher Review Actions" in res_detail.text


def test_all_nine_teacher_review_actions():
    _login("teacher@univ.edu")

    actions_to_test = [
        ("accept", {}, "COMPLETED"),
        ("confirm_pro", {}, "COMPLETED"),
        ("confirm_novelty", {}, "HUMAN_REVIEW"),
        ("resolve_authorship", {}, "HUMAN_REVIEW"),
        ("flag", {"reason": "Requires second audit"}, "HUMAN_REVIEW"),
        ("quarantine", {"reason": "Suspicious OCR"}, "QUARANTINED"),
        ("wrong_file", {"reason": "Uploaded Java file"}, "FAILED"),
        ("override", {"target_field": "capability_band", "original_value": "Basic", "override_value": "Pro", "reason": "Demonstrated advanced knowledge in lab"}, "HUMAN_REVIEW"),
        ("comment", {"comment": "Great problem solving"}, "HUMAN_REVIEW"),
    ]

    for action_name, payload, expected_status in actions_to_test:
        db = SessionLocal()
        try:
            sub = _build_submission(db, status="HUMAN_REVIEW")
            s_id = sub.id
        finally:
            db.close()

        post_data = {"action": action_name, **payload}
        res = client.post(f"/teacher/review/{s_id}/action", data=post_data)
        assert res.status_code == 303

        db = SessionLocal()
        try:
            updated_sub = db.query(Submission).filter_by(id=s_id).first()
            assert updated_sub.status == expected_status

            if action_name == "override":
                override = db.query(TeacherOverride).filter_by(submission_id=s_id).first()
                assert override is not None
                assert override.target_field == "capability_band"
                assert override.override_value == "Pro"
        finally:
            db.close()


def test_teacher_review_rbac_protection():
    client.cookies.clear()
    _login("student@univ.edu")

    res = client.get("/teacher/review")
    assert res.status_code in [303, 307, 403]
