from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.dependencies import SESSION_COOKIE_NAME
from app.database.session import SessionLocal
from app.main import app, seed_demo_users
from app.models import (
    AgentOutput,
    AgentRun,
    ClassAnalytics,
    ClassGroup,
    CohortAnalytics,
    LabRound,
    ProblemPack,
    ProgramSubmission,
    Student,
    Submission,
    Teacher,
    TeacherOverride,
)
from app.services.a9_service import approve_and_release_student_report
from app.services.audit_service import get_audit_trail
from app.services.evaluation_orchestrator import EvaluationOrchestrator
from app.services.review_service import process_teacher_review_action



client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def _login(role_email: str):
    client.cookies.clear()
    res = client.post("/login", data={"email": role_email, "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)


def test_full_system_e2e_pipeline_lifecycle():
    db = SessionLocal()
    try:
        # Step 1: Query Seeded Entities
        student = db.query(Student).first()
        teacher = db.query(Teacher).first()

        # Step 2: Create Active Lab Round & Multi-Program Submission
        lab_round = db.query(LabRound).first()
        sub = Submission(
            student_id=student.id,
            lab_round_id=lab_round.id,
            submitted_at=datetime.now(timezone.utc),
            status="QUEUED",
        )
        db.add(sub)
        db.commit()
        sub_id = sub.id

        # Multi-Program ZIP Upload Simulation
        p1 = ProgramSubmission(
            submission_id=sub_id,
            program_number=1,
            source_code="#include <stdio.h>\nint main() { printf(\"Search\"); return 0; }",
            filename="binary_search.c",
        )
        p2 = ProgramSubmission(
            submission_id=sub_id,
            program_number=2,
            source_code="#include <stdio.h>\nint main() { printf(\"Matrix\"); return 0; }",
            filename="matrix_mul.c",
        )
        db.add_all([p1, p2])
        db.commit()

        # Step 3: Run Stage 0 (S0) Static Analysis & Execution Sandbox
        from app.services.s0_analysis_service import run_s0_program_analysis
        run_s0_program_analysis(db, p1.id)
        run_s0_program_analysis(db, p2.id)


        # Step 4: Execute Full Multi-Stage Orchestration Pipeline (Stages 1..5)
        orchestrator = EvaluationOrchestrator(db)
        eval_result = orchestrator.run_pipeline(sub_id)

        assert eval_result["submission_id"] == sub_id
        assert eval_result["status"] in ["COMPLETED", "HUMAN_REVIEW"]



        # Step 5: Validate Agent Runs & Outputs (A1..A9)
        agent_runs = db.query(AgentRun).filter_by(submission_id=sub_id).all()
        run_names = {r.agent_name for r in agent_runs}

        expected_agents = {
            "A1_StandardsAuditor",
            "A2_LogicAuditor",
            "A3_ReportAuditor",
            "A4_HonestyAuditor",
            "A5_ConceptProber",
            "A6_NoveltyAssessor",
            "A7_CapabilityClassifier",
            "A8_VivaComposer",
            "A9_StudentReport",
        }
        for ag in expected_agents:
            assert ag in run_names, f"Agent '{ag}' missing from E2E evaluation runs!"

        # Step 6: Validate Stage 5 Class & Cohort Analytics (A10, A11)
        class_analytics = db.query(ClassAnalytics).first()
        assert class_analytics is not None

        cohort_analytics = db.query(CohortAnalytics).filter_by(lab_round_id=lab_round.id).first()
        assert cohort_analytics is not None
        assert len(cohort_analytics.analytics_json.get("coordinator_actions", [])) == 3

        # Step 7: Teacher Review Gate & Score Override Action
        review_res = process_teacher_review_action(
            db=db,
            submission_id=sub_id,
            teacher_id=teacher.id,
            action="override",
            target_field="capability_band",
            original_value="INTERMEDIATE",
            override_value="PRO",
            reason="Demonstrated advanced algorithms knowledge in oral presentation.",
        )
        assert review_res["status"] in ["COMPLETED", "HUMAN_REVIEW"]



        # Verify TeacherOverride record created
        override_db = db.query(TeacherOverride).filter_by(submission_id=sub_id).first()
        assert override_db is not None
        assert override_db.override_value == "PRO"

        # Step 8: Teacher Approve & Release Student Report
        release_res = approve_and_release_student_report(db, sub_id)
        assert release_res.output_json["released"] is True


        # Step 9: Student Report Console & Release Gate Access
        _login("student@univ.edu")
        report_res = client.get(f"/student/report/{sub_id}")
        assert report_res.status_code == 200
        assert "Student Feedback Report" in report_res.text
        assert "Program Evaluation Summary" in report_res.text

        # Strict Privacy Rule Verification
        forbidden_privacy_terms = ["capability_band", "review_priority", "teacher-only evidence"]
        report_html_lower = report_res.text.lower()
        for term in forbidden_privacy_terms:
            assert term not in report_html_lower, f"Privacy breach: Internal term '{term}' exposed to student!"

        # Step 10: Audit Telemetry Integrity
        audit_trail = get_audit_trail(db)
        assert audit_trail["total_events"] > 0
        assert audit_trail["total_tokens"] > 0

    finally:
        db.close()
