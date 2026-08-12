from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.dependencies import SESSION_COOKIE_NAME
from app.agents.a6_novelty_assessor import A6NoveltyAssessorAgent
from app.agents.context import AgentContext
from app.database.session import SessionLocal
from app.main import app, seed_demo_users
from app.models import LabRound, ProgramSubmission, ReportPage, Student, Submission
from app.services.a6_service import run_a6_novelty_assessor


client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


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
            source_code="#include <stdio.h>\nint main() { int x = 0; while (x < 3) { x++; } printf(\"done\"); return 0; }",
            filename="a6_test.c",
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


def test_a6_agent_schema_and_confirmation_rule():
    agent = A6NoveltyAssessorAgent()
    context = AgentContext(
        submission_id="sub-a6",
        c_sources={1: "#include <stdio.h>\nint main() { return 0; }"},
        problem_pack_payload={
            "programs": [
                {"program_number": 1, "novelty_baseline": {"ast_depth_mean": 2.0, "cyclomatic_complexity": 1}}
            ]
        },
        s0_static_results={1: {"ast_metrics": {"max_nesting_depth": 4, "cyclomatic_complexity": 5}}},
        previous_agent_outputs={
            "A1_StandardsAuditor": {"style_score": 96},
            "A2_LogicAuditor": {"logic_score": 94},
            "A4_HonestyAuditor": {"review_priority": "HIGH"},
        },
    )

    result = agent.run(context)

    assert result.agent_name == "A6_NoveltyAssessor"
    assert result.schema_valid is True
    assert result.quarantined is False
    assert result.structured_data["novelty_classification"] in {"below_baseline", "baseline", "baseline_plus", "novel"}
    assert "novelty_candidate" in result.structured_data
    assert "teacher_confirmation_required" in result.structured_data


def test_a6_service_and_teacher_view_rendering():
    db = SessionLocal()
    try:
        sub = _build_submission(db)
        out_rec = run_a6_novelty_assessor(db, sub.id)
        assert out_rec.id is not None
        assert out_rec.schema_valid is True
        assert "novelty_classification" in out_rec.output_json
        sub_id = sub.id
    finally:
        db.close()

    l_res = client.post("/login", data={"email": "teacher@univ.edu", "password": "password123"})
    assert l_res.status_code == 303
    cookie = l_res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie, domain="testserver")

    detail_res = client.get(f"/student/submissions/{sub_id}", headers={"Accept": "text/html"})
    assert detail_res.status_code == 200
    assert "A6 Novelty Assessor" in detail_res.text
    assert "Novelty Classification" in detail_res.text
