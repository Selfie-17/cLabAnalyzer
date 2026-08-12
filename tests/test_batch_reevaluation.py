from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.dependencies import SESSION_COOKIE_NAME
from app.database.session import SessionLocal
from app.main import app, seed_demo_users
from app.models import AgentRun, LabRound, Student, Submission, Teacher, TeacherOverride, UserRole
from app.services.batch_reevaluation_service import BatchReevaluationService


client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def _login(role_email: str):
    client.cookies.clear()
    res = client.post("/login", data={"email": role_email, "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)


def _seed_submission_with_teacher_override(db):
    student = db.query(Student).first()
    teacher = db.query(Teacher).first()
    lab_round = db.query(LabRound).first()

    if not lab_round:
        pack = db.query(ProblemPack).first()
        if not pack:
            t_id = teacher.id if teacher else None
            pack = ProblemPack(title="Batch Reeval Pack", code="PP-BATCH-TEST", created_by_id=t_id)
            db.add(pack)
            db.commit()
            db.refresh(pack)

        lab_round = LabRound(
            class_id=student.id if student else "class-test",
            title="Batch Test Round",
            problem_pack_id=pack.id,
            start_time=datetime.now(timezone.utc),
            end_time=datetime.now(timezone.utc),
            status="ACTIVE"
        )
        db.add(lab_round)
        db.commit()
        db.refresh(lab_round)

    sub = Submission(
        student_id=student.id,
        lab_round_id=lab_round.id,
        submitted_at=datetime.now(timezone.utc),
        status="HUMAN_REVIEW",
    )
    db.add(sub)
    db.commit()

    override = TeacherOverride(
        submission_id=sub.id,
        teacher_id=teacher.id,
        target_field="honesty_score",
        original_value="60",
        override_value="100",
        reason="Verified original work in viva interview.",
    )
    db.add(override)
    db.commit()
    return sub, override


def test_batch_reevaluation_and_override_preservation():
    db = SessionLocal()
    try:
        sub, override = _seed_submission_with_teacher_override(db)
        sub_id = sub.id
        override_id = override.id
    finally:
        db.close()

    _login("admin@univ.edu")

    # 1. Trigger Batch Job via POST
    res_trigger = client.post(
        "/admin/batch-reevaluate",
        data={"version_tag": "v2.5-backfill", "lab_round_id": sub.lab_round_id},

    )
    assert res_trigger.status_code == 303
    redirect_url = res_trigger.headers["location"]
    job_id = redirect_url.split("/")[-1]

    # 2. View Batch Job Status Console via GET
    res_console = client.get(f"/admin/batch-jobs/{job_id}")
    assert res_console.status_code == 200
    assert "Background Jobs Console" in res_console.text
    assert "v2.5-backfill" in res_console.text
    assert "Overrides Preserved" in res_console.text

    # 3. VERIFY STRICT PRESERVATION OF TEACHER OVERRIDE
    db = SessionLocal()
    try:
        ov = db.query(TeacherOverride).filter_by(id=override_id).first()
        assert ov is not None
        assert ov.override_value == "100"
        assert ov.reason == "Verified original work in viva interview."

        # Verify job stats recorded override preservation
        job_info = BatchReevaluationService.get_job_status(job_id)
        assert job_info["overrides_preserved_count"] >= 1
        assert job_info["status"] == "COMPLETED"
    finally:
        db.close()


def test_batch_reevaluation_rbac():
    client.cookies.clear()
    _login("student@univ.edu")

    res = client.post("/admin/batch-reevaluate", data={"version_tag": "v2.0"})
    assert res.status_code in [303, 307, 403]
