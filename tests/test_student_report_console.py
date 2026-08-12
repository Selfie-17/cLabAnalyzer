from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.dependencies import SESSION_COOKIE_NAME
from app.database.session import SessionLocal
from app.main import app, seed_demo_users
from app.models import LabRound, ProgramSubmission, Student, Submission
from app.services.a9_service import approve_and_release_student_report, run_a9_student_report


client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def _login(role_email: str):
    client.cookies.clear()
    res = client.post("/login", data={"email": role_email, "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)


def _build_submission_with_a9(db, released=False):
    student = db.query(Student).first()
    lab_round = db.query(LabRound).first()

    sub = Submission(
        student_id=student.id,
        lab_round_id=lab_round.id,
        submitted_at=datetime.now(timezone.utc),
        status="HUMAN_REVIEW" if not released else "COMPLETED",
    )
    db.add(sub)
    db.commit()

    db.add(
        ProgramSubmission(
            submission_id=sub.id,
            program_number=1,
            source_code="#include <stdio.h>\nint main() { return 0; }",
            filename="report_test.c",
        )
    )
    db.commit()

    run_a9_student_report(db, sub.id)
    if released:
        approve_and_release_student_report(db, sub.id)

    return sub


def test_student_report_release_gate_pending():
    db = SessionLocal()
    try:
        sub = _build_submission_with_a9(db, released=False)
        sub_id = sub.id
    finally:
        db.close()

    _login("student@univ.edu")
    res = client.get(f"/student/report/{sub_id}")
    assert res.status_code == 200
    assert "Report Pending Teacher Release" in res.text


def test_student_report_release_gate_approved_and_privacy_filter():
    db = SessionLocal()
    try:
        sub = _build_submission_with_a9(db, released=True)
        sub_id = sub.id
    finally:
        db.close()

    _login("student@univ.edu")
    res = client.get(f"/student/report/{sub_id}")
    assert res.status_code == 200
    assert "Student Feedback Report" in res.text
    assert "Program Evaluation Summary" in res.text
    assert "What Worked Well" in res.text
    assert "Strongest Work Highlight" in res.text
    assert "Key Targeted Improvements" in res.text
    assert "Corrective Refactoring Actions" in res.text

    # STRICT PRIVACY RULE VERIFICATION
    forbidden_internal_terms = [
        "capability_band",
        "review_priority",
        "teacher-only evidence",
        "internal_metrics",
    ]
    res_text_lower = res.text.lower()
    for term in forbidden_internal_terms:
        assert term not in res_text_lower, f"Forbidden internal evaluation field '{term}' found in student-facing HTML report!"


def test_student_report_rbac_unauthorized_student():
    db = SessionLocal()
    try:
        sub = _build_submission_with_a9(db, released=True)
        sub_id = sub.id
    finally:
        db.close()

    client.cookies.clear()
    # Unauthenticated user should redirect or 401/307
    res = client.get(f"/student/report/{sub_id}")
    assert res.status_code in [303, 307, 401]
