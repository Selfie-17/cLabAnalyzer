from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.dependencies import SESSION_COOKIE_NAME
from app.database.session import SessionLocal
from app.main import app, seed_demo_users
from app.models import ExaminerRecord, LabRound, ProgramSubmission, ReportPage, Student, Submission, Teacher, VivaSession
from app.services.a8_service import run_a8_viva_composer


client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def _login(role_email: str):
    res = client.post("/login", data={"email": role_email, "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie, domain="testserver")


def _build_viva_submission(db):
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
            source_code="#include <stdio.h>\nint main() { printf(\"test\\n\"); return 0; }",
            filename="examiner_test.c",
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

    run_a8_viva_composer(db, sub.id)
    viva_sess = db.query(VivaSession).filter_by(submission_id=sub.id).first()
    return viva_sess


def test_examiner_console_rendering_and_rbac():
    db = SessionLocal()
    try:
        viva_sess = _build_viva_submission(db)
        viva_id = viva_sess.id
    finally:
        db.close()

    # Unauthenticated / Student access denied
    _login("student@univ.edu")
    res_student = client.get(f"/teacher/viva/{viva_id}/conduct")
    assert res_student.status_code in [403, 303, 307]


    # Teacher access granted
    _login("teacher@univ.edu")
    res_teacher = client.get(f"/teacher/viva/{viva_id}/conduct", headers={"Accept": "text/html"})
    print("RES_TEACHER STATUS:", res_teacher.status_code)
    print("RES_TEACHER TEXT:", res_teacher.text[:300])
    assert res_teacher.status_code == 200
    assert "Examiner Console" in res_teacher.text
    assert "Stage 1 - Recall" in res_teacher.text



def test_submit_examiner_record_workflow():
    db = SessionLocal()
    try:
        viva_sess = _build_viva_submission(db)
        viva_id = viva_sess.id
    finally:
        db.close()

    _login("teacher@univ.edu")

    form_data = {
        "eval_Q1": "CORRECT",
        "eval_Q2": "CORRECT",
        "eval_Q3": "CORRECT",
        "eval_Q4": "INCORRECT",
        "eval_Q5": "CORRECT",
        "eval_Q6": "CORRECT",
        "eval_Q7": "CORRECT",
        "eval_Q8": "CORRECT",
        "confirmed_band": "Pro",
        "authorship_resolved": "true",
        "model_band_agreed": "true",
        "notes": "Excellent performance during viva questioning.",
    }

    res = client.post(f"/teacher/viva/{viva_id}/examiner-record", data=form_data)
    assert res.status_code == 303

    db = SessionLocal()
    try:
        updated_viva = db.query(VivaSession).filter_by(id=viva_id).first()
        assert updated_viva.status == "COMPLETED"
        assert updated_viva.score is not None
        assert updated_viva.score == 87.5  # 7 out of 8 correct = 87.5%

        record = db.query(ExaminerRecord).filter_by(viva_session_id=viva_id).first()
        assert record is not None
        assert record.stage_evaluations_json["confirmed_band"] == "Pro"
        assert record.stage_evaluations_json["authorship_resolved"] is True
        assert record.stage_evaluations_json["question_evaluations"]["Q1"] == "CORRECT"
        assert record.stage_evaluations_json["question_evaluations"]["Q4"] == "INCORRECT"
        assert "Excellent performance" in record.notes
    finally:
        db.close()
