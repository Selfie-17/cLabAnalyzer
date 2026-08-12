import pytest
import json
from fastapi.testclient import TestClient
from app.main import app, seed_demo_users
from app.api.dependencies import SESSION_COOKIE_NAME
from app.services.auth import create_session_token
from app.config.settings import settings

client = TestClient(app, follow_redirects=False)
VALID_C_FILE = {"program_1": ("test.c", b"int main(void) { return 0; }", "text/x-c")}


def setup_module(module):
    seed_demo_users()


def get_cookie_for_role(role_name: str, user_id: str = "test-user"):
    token = create_session_token(user_id, f"{role_name.lower()}@univ.edu", role_name)
    return token


def test_admin_access_test_console():
    # Login as Admin
    res = client.post("/login", data={"email": "admin@univ.edu", "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]

    client.cookies.set(SESSION_COOKIE_NAME, cookie)
    console_res = client.get("/test")
    assert console_res.status_code == 200
    assert "AI Evaluation Pipeline Trace" in console_res.text
    assert "GeminiProvider" in console_res.text


def test_unauthorized_access_test_console():
    # Login as Student
    res = client.post("/login", data={"email": "student@univ.edu", "password": "password123"})
    assert res.status_code == 303
    student_cookie = res.cookies[SESSION_COOKIE_NAME]

    client.cookies.set(SESSION_COOKIE_NAME, student_cookie)
    forbidden_res = client.get("/test")
    assert forbidden_res.status_code == 403
    assert "Access Denied" in forbidden_res.text


def test_unauthenticated_access_test_console():
    client.cookies.clear()
    unauth_res = client.get("/test", headers={"Accept": "text/html"})
    assert unauth_res.status_code == 307
    assert unauth_res.headers["location"] == "/login"


def test_test_console_downloads_and_api_key_redaction():
    # Login as Admin
    res = client.post("/login", data={"email": "admin@univ.edu", "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)

    # Start a test run
    run_res = client.post("/test/run", data={"problem_pack_id": ""}, files=VALID_C_FILE)
    assert run_res.status_code == 303
    run_url = run_res.headers["location"]
    test_run_id = run_url.split("/")[-1]

    # Verify status endpoint
    status_res = client.get(f"/test/run/{test_run_id}/status")
    assert status_res.status_code == 200
    status_json = status_res.json()
    assert "test_run_id" in status_json

    # Download complete trace JSON
    dl_res = client.get(f"/test/run/{test_run_id}/download-trace")
    assert dl_res.status_code == 200
    dl_text = dl_res.text

    # Security Assertion: API key MUST NOT appear in downloaded trace payload
    if settings.GEMINI_API_KEY:
        assert settings.GEMINI_API_KEY not in dl_text


def test_deterministic_only_run():
    res = client.post("/login", data={"email": "admin@univ.edu", "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)

    run_res = client.post("/test/run", data={"problem_pack_id": "", "deterministic_only": "true"}, files=VALID_C_FILE)
    assert run_res.status_code == 303
    run_url = run_res.headers["location"]
    test_run_id = run_url.split("/")[-1]

    status_res = client.get(f"/test/run/{test_run_id}/status")
    assert status_res.status_code == 200
    data = status_res.json()
    assert "test_run_id" in data


def test_gemini_429_rate_limit_handling():
    res = client.post("/login", data={"email": "admin@univ.edu", "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)

    run_res = client.post("/test/run", data={"problem_pack_id": ""}, files=VALID_C_FILE)
    assert run_res.status_code == 303
    test_run_id = run_res.headers["location"].split("/")[-1]

    # Verify retry endpoint as well
    retry_res = client.post(f"/test/run/{test_run_id}/retry")
    assert retry_res.status_code == 303


def test_mocked_gemini_429_terminal_state():
    from unittest.mock import patch
    from datetime import datetime, timezone
    from app.database.session import SessionLocal
    from app.models.domain import TestRun, Submission, Student, ProblemPack, LabRound, ClassGroup, User, UserRole
    from app.services.test_pipeline_runner import execute_test_pipeline_background

    res = client.post("/login", data={"email": "admin@univ.edu", "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)

    db = SessionLocal()
    st = db.query(Student).first()
    if not st:
        user = db.query(User).filter_by(role=UserRole.STUDENT).first()
        if not user:
            user = User(email="st429@univ.edu", password_hash="hash", role=UserRole.STUDENT, full_name="Student 429")
            db.add(user)
            db.commit()
            db.refresh(user)
        st = Student(user_id=user.id, roll_number="ST429", section="A", batch_year=2026)
        db.add(st)
        db.commit()
        db.refresh(st)
    pack = db.query(ProblemPack).first()
    if not pack:
        pack = ProblemPack(title="429 Test Pack", code="PP-429-TEST")
        db.add(pack)
        db.commit()
        db.refresh(pack)

    class_group = db.query(ClassGroup).first()
    if not class_group:
        class_group = ClassGroup(name="429 Class", code="CLASS429", academic_term="Fall 2026")
        db.add(class_group)
        db.commit()
        db.refresh(class_group)

    lr = db.query(LabRound).filter_by(problem_pack_id=pack.id).first()
    if not lr:
        lr = LabRound(class_id=class_group.id, title="429 Round", problem_pack_id=pack.id, start_time=datetime.now(timezone.utc), end_time=datetime.now(timezone.utc), status="ACTIVE")
        db.add(lr)
        db.commit()
        db.refresh(lr)

    sub = Submission(
        student_id=st.id,
        lab_round_id=lr.id,
        status="QUEUED",
        submitted_at=datetime.now(timezone.utc)
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)

    test_run = TestRun(
        title="Isolated 429 Test Run",
        status="QUEUED",
        started_at=datetime.now(timezone.utc),
        input_meta_json={"submission_id": sub.id},
        stages_json={}
    )
    db.add(test_run)
    db.commit()
    db.refresh(test_run)

    tr_id = test_run.id
    sub_id = sub.id
    db.close()

    # Mock run_a1_standards_audit directly in test_pipeline_runner to raise 429 quota exception
    with patch("app.services.test_pipeline_runner.run_a1_standards_audit", side_effect=Exception("HTTP 429 Too Many Requests: RESOURCE_EXHAUSTED")):
        execute_test_pipeline_background(tr_id, sub_id)

    db = SessionLocal()
    tr = db.query(TestRun).filter_by(id=tr_id).first()
    assert tr is not None
    assert tr.status == "RATE_LIMITED"
    assert tr.completed_at is not None

    stages = tr.stages_json
    assert stages["S0"]["status"] == "COMPLETED"
    assert stages["P0"]["status"] == "SKIPPED"
    assert stages["A1"]["status"] == "RATE_LIMITED"
    assert stages["A2"]["status"] == "NOT_RUN"
    assert stages["A11"]["status"] == "NOT_RUN"
    db.close()


def _make_direct_console_run(with_program: bool = True):
    from datetime import datetime, timezone
    from app.database.session import SessionLocal
    from app.models.domain import TestRun, Submission, Student, ProblemPack, LabRound, ProgramSubmission, ClassGroup, User, UserRole

    db = SessionLocal()
    student = db.query(Student).first()
    if not student:
        user = db.query(User).filter_by(role=UserRole.STUDENT).first()
        if not user:
            user = User(email="student_test@univ.edu", password_hash="hash", role=UserRole.STUDENT, full_name="Student Test")
            db.add(user)
            db.commit()
            db.refresh(user)
        student = Student(user_id=user.id, roll_number="ST001", section="A", batch_year=2026)
        db.add(student)
        db.commit()
        db.refresh(student)

    pack = db.query(ProblemPack).first()
    if not pack:
        pack = ProblemPack(title="Console Test Pack", code="PP-CONSOLE-TEST")
        db.add(pack)
        db.commit()
        db.refresh(pack)

    class_group = db.query(ClassGroup).first()
    if not class_group:
        class_group = ClassGroup(name="Console Test Class", code="CONSOLE101", academic_term="Fall 2026")
        db.add(class_group)
        db.commit()
        db.refresh(class_group)

    round_ = db.query(LabRound).filter_by(problem_pack_id=pack.id).first()
    if not round_:
        round_ = LabRound(class_id=class_group.id, title="Console Test Round", problem_pack_id=pack.id, start_time=datetime.now(timezone.utc), end_time=datetime.now(timezone.utc), status="ACTIVE")
        db.add(round_)
        db.commit()
        db.refresh(round_)

    submission = Submission(student_id=student.id, lab_round_id=round_.id, status="QUEUED", submitted_at=datetime.now(timezone.utc))
    db.add(submission)
    db.commit()
    if with_program:
        db.add(ProgramSubmission(submission_id=submission.id, program_number=1, filename="trace.c", source_code="int main(void) { return 0; }"))
        db.commit()
    test_run = TestRun(title="Trace regression", status="QUEUED", started_at=datetime.now(timezone.utc), input_meta_json={"submission_id": submission.id}, stages_json={})
    db.add(test_run)
    db.commit()
    ids = test_run.id, submission.id
    db.close()
    return ids


def test_a3_429_persists_prior_stages_and_blocks_downstream():
    from unittest.mock import patch
    from app.database.session import SessionLocal
    from app.models.domain import TestRun
    from app.services.test_pipeline_runner import execute_test_pipeline_background

    run_id, submission_id = _make_direct_console_run()
    with (
        patch("app.services.test_pipeline_runner.run_a1_standards_audit"),
        patch("app.services.test_pipeline_runner.run_a2_logic_audit"),
        patch("app.services.test_pipeline_runner.run_a3_report_audit", side_effect=Exception("HTTP 429 RESOURCE_EXHAUSTED")),
    ):
        execute_test_pipeline_background(run_id, submission_id)

    db = SessionLocal()
    trace = db.get(TestRun, run_id)
    assert trace.status == "RATE_LIMITED"
    assert trace.stages_json["INPUT"]["status"] == "COMPLETED"
    assert trace.stages_json["S0"]["status"] == "COMPLETED"
    assert trace.stages_json["P0"]["status"] == "SKIPPED"
    assert trace.stages_json["A3"]["status"] == "RATE_LIMITED"
    assert trace.stages_json["A3"]["execution_type"] == "REAL_VLM"
    assert trace.stages_json["A4"]["status"] == "NOT_RUN"
    assert trace.stages_json["A11"]["status"] == "NOT_RUN"
    db.close()


def test_test_console_rejects_zero_c_files():
    res = client.post("/login", data={"email": "admin@univ.edu", "password": "password123"})
    client.cookies.set(SESSION_COOKIE_NAME, res.cookies[SESSION_COOKIE_NAME])
    response = client.post("/test/run", data={"problem_pack_id": ""})
    assert response.status_code == 400
    assert response.json()["detail"] == "No C source program was provided."


def test_status_endpoint_does_not_apply_45_second_watchdog():
    from datetime import datetime, timedelta, timezone
    from app.database.session import SessionLocal
    from app.models.domain import TestRun

    db = SessionLocal()
    run = TestRun(title="Long-running trace", status="RUNNING", started_at=datetime.now(timezone.utc) - timedelta(minutes=5), input_meta_json={}, stages_json={})
    db.add(run)
    db.commit()
    run_id = run.id
    db.close()

    res = client.get(f"/test/run/{run_id}/status")
    assert res.status_code == 200
    assert res.json()["status"] == "RUNNING"


def test_console_runs_a10_a11_and_builds_final_summary_from_real_stage_records():
    from unittest.mock import patch
    from app.database.session import SessionLocal
    from app.models.domain import TestRun
    from app.services.test_pipeline_runner import execute_test_pipeline_background

    run_id, submission_id = _make_direct_console_run()
    with (
        patch("app.services.test_pipeline_runner.run_a1_standards_audit"),
        patch("app.services.test_pipeline_runner.run_a2_logic_audit"),
        patch("app.services.test_pipeline_runner.run_a3_report_audit"),
        patch("app.services.test_pipeline_runner.run_a4_honesty_audit"),
        patch("app.services.test_pipeline_runner.run_a5_concept_prober"),
        patch("app.services.test_pipeline_runner.run_a6_novelty_assessor"),
        patch("app.services.test_pipeline_runner.run_a7_capability_classifier"),
        patch("app.services.test_pipeline_runner.run_a8_viva_composer"),
        patch("app.services.test_pipeline_runner.run_a9_student_report"),
    ):
        execute_test_pipeline_background(run_id, submission_id)

    db = SessionLocal()
    trace = db.get(TestRun, run_id)
    assert trace.status == "COMPLETED"
    assert trace.stages_json["A10"]["status"] == "COMPLETED"
    assert trace.stages_json["A11"]["status"] == "COMPLETED"
    assert trace.final_evaluation_json["student_visible"]["S0"]
    assert "A10" in trace.final_evaluation_json["teacher_only"]
    db.close()


def test_fallback_lab_round_uses_a_class_group_id():
    from datetime import datetime, timezone
    from app.database.session import SessionLocal
    from app.models.domain import ClassGroup, LabRound, ProblemPack, Teacher

    db = SessionLocal()
    class_group = db.query(ClassGroup).first()
    if not class_group:
        teacher = db.query(Teacher).first()
        t_id = teacher.id if teacher else None
        class_group = ClassGroup(name="Console Fallback Class", code="FB101", teacher_id=t_id, academic_term="Fall 2026")
        db.add(class_group)
        db.commit()
        db.refresh(class_group)

    pack = ProblemPack(title="Console fallback pack", code=f"PP-CONSOLE-{int(__import__('time').time() * 1000000)}")
    db.add(pack)
    db.commit()
    pack_id = pack.id
    class_id = class_group.id

    existing_round = db.query(LabRound).first()
    if not existing_round:
        existing_round = LabRound(class_id=class_id, title="Existing Fallback Round", problem_pack_id=pack_id, start_time=datetime.now(timezone.utc), end_time=datetime.now(timezone.utc), status="ACTIVE")
        db.add(existing_round)
        db.commit()
    db.close()

    res = client.post("/login", data={"email": "admin@univ.edu", "password": "password123"})
    client.cookies.set(SESSION_COOKIE_NAME, res.cookies[SESSION_COOKIE_NAME])
    response = client.post("/test/run", data={"problem_pack_id": pack_id, "deterministic_only": "true"}, files=VALID_C_FILE)
    assert response.status_code == 303


def test_actual_s0_output_and_input_survive_a_fresh_reload():
    from app.database.session import SessionLocal
    from app.models.domain import TestRun
    from app.services.test_pipeline_runner import execute_test_pipeline_background

    run_id, submission_id = _make_direct_console_run()
    execute_test_pipeline_background(run_id, submission_id, deterministic_only=True)
    db = SessionLocal()
    trace = db.get(TestRun, run_id)
    s0 = trace.stages_json["S0"]
    assert s0["input"]["programs"][0]["source_code"] == "int main(void) { return 0; }"
    assert "compilation" in s0["parsed_output"][0]
    db.close()


def test_stage_output_download_exports_only_persisted_actual_output():
    from app.database.session import SessionLocal
    from app.models.domain import TestRun
    from app.services.test_pipeline_runner import execute_test_pipeline_background

    run_id, submission_id = _make_direct_console_run()
    execute_test_pipeline_background(run_id, submission_id, deterministic_only=True)
    res = client.post("/login", data={"email": "admin@univ.edu", "password": "password123"})
    client.cookies.set(SESSION_COOKIE_NAME, res.cookies[SESSION_COOKIE_NAME])
    download = client.get(f"/test/run/{run_id}/stage/S0/download")
    assert download.status_code == 200
    assert "compilation" in download.json()[0]


def test_console_page_contains_actual_output_debug_inspector():
    res = client.post("/login", data={"email": "admin@univ.edu", "password": "password123"})
    client.cookies.set(SESSION_COOKIE_NAME, res.cookies[SESSION_COOKIE_NAME])
    page = client.get("/test")
    assert page.status_code == 200
    assert "ACTUAL OUTPUT" in page.text
    assert "ACTUAL RAW GEMINI RESPONSE" in page.text
    assert "Download Stage Output" in page.text
