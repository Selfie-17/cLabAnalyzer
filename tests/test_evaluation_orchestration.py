from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.dependencies import SESSION_COOKIE_NAME
from app.database.session import SessionLocal
from app.main import app, seed_demo_users
from app.models import AgentRun, ClassAnalytics, CohortAnalytics, LabRound, ProgramSubmission, ReportPage, Student, Submission, VivaSession
from app.services.evaluation_orchestrator import EvaluationOrchestrator


client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def _login(role_email: str):
    res = client.post("/login", data={"email": role_email, "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie, domain="testserver")


def _build_submission(db):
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
            source_code="#include <stdio.h>\nint main() { printf(\"orch test\\n\"); return 0; }",
            filename="orch_test.c",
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
    return sub


def test_full_pipeline_orchestration_execution():
    db = SessionLocal()
    try:
        sub = _build_submission(db)
        orchestrator = EvaluationOrchestrator(db)
        result = orchestrator.run_pipeline(sub.id)

        assert result["submission_id"] == sub.id
        assert result["resumable"] is True
        assert result["idempotent"] is True
        assert result["status"] in ["COMPLETED", "HUMAN_REVIEW"]

        # Verify all agent runs exist in database
        agent_names = [
            "A1_StandardsAuditor", "A2_LogicAuditor", "A3_ReportAuditor",
            "A4_HonestyAuditor", "A5_ConceptProber", "A6_NoveltyAssessor",
            "A7_CapabilityClassifier", "A8_VivaComposer", "A9_StudentReport"
        ]
        for name in agent_names:
            run_rec = db.query(AgentRun).filter_by(submission_id=sub.id, agent_name=name).first()
            assert run_rec is not None
            assert run_rec.status == "SUCCESS"

        # Verify VivaSession created
        viva_sess = db.query(VivaSession).filter_by(submission_id=sub.id).first()
        assert viva_sess is not None

        # Verify ClassAnalytics & CohortAnalytics updated
        ca = db.query(ClassAnalytics).filter_by(lab_round_id=sub.lab_round_id).first()
        assert ca is not None
        co = db.query(CohortAnalytics).filter_by(lab_round_id=sub.lab_round_id).first()
        assert co is not None
    finally:
        db.close()


def test_pipeline_resumability_and_idempotency():
    db = SessionLocal()
    try:
        sub = _build_submission(db)
        orchestrator = EvaluationOrchestrator(db)

        # Run first time
        res1 = orchestrator.run_pipeline(sub.id)
        runs_count_initial = db.query(AgentRun).filter_by(submission_id=sub.id).count()

        # Run second time (idempotency check)
        res2 = orchestrator.run_pipeline(sub.id)
        runs_count_second = db.query(AgentRun).filter_by(submission_id=sub.id).count()

        assert runs_count_initial == runs_count_second
        assert res1["status"] == res2["status"]
    finally:
        db.close()


def test_orchestration_api_endpoint():
    db = SessionLocal()
    try:
        sub = _build_submission(db)
        sub_id = sub.id
    finally:
        db.close()

    _login("teacher@univ.edu")
    res = client.post(f"/teacher/submissions/{sub_id}/evaluate")
    assert res.status_code == 200
    data = res.json()
    assert data["submission_id"] == sub_id
    assert "status" in data
    assert data["idempotent"] is True
