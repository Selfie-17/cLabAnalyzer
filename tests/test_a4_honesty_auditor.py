from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.main import app, seed_demo_users
from app.api.dependencies import SESSION_COOKIE_NAME
from app.agents.a4_honesty_auditor import A4HonestyAuditorAgent
from app.agents.context import AgentContext
from app.database.session import SessionLocal
from app.models import AgentOutput, AgentRun, LabRound, ProgramSubmission, ReportPage, Submission, Student
from app.services.a4_service import run_a4_honesty_audit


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

    prog = ProgramSubmission(
        submission_id=sub.id,
        program_number=1,
        source_code="#include <stdio.h>\nint main() { printf(\"A4 audit\"); return 0; }",
        filename="a4_test.c",
    )
    db.add(prog)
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


def test_a4_agent_schema_and_teacher_only_flag():
    agent = A4HonestyAuditorAgent()
    context = AgentContext(
        submission_id="sub-a4",
        c_sources={1: "#include <stdio.h>\nint main() { return 0; }"},
        s0_static_results={1: {"similarity": {"jaccard_baseline": 0.12, "similarity_band": "NORMAL"}}},
        previous_agent_outputs={
            "A1_StandardsAuditor": {"style_score": 85},
            "A2_LogicAuditor": {"logic_score": 84, "algorithm_correctness": "CORRECT"},
            "A3_ReportAuditor": {"confidence": 0.9, "ocr_score": 90, "human_review_required": False},
        },
    )

    result = agent.run(context)

    assert result.agent_name == "A4_HonestyAuditor"
    assert result.schema_valid is True
    assert result.quarantined is False
    assert result.structured_data["teacher_only"] is True
    assert result.structured_data["alignment"] in {"ALIGNED", "PARTIALLY_ALIGNED", "DIVERGENT"}
    assert "verification_questions" in result.structured_data
    assert "s0_similarity" in result.structured_data


def test_a4_service_and_teacher_view_rendering():
    db = SessionLocal()
    try:
        sub = _build_submission(db)
        out_rec = run_a4_honesty_audit(db, sub.id)
        assert out_rec.id is not None
        assert out_rec.schema_valid is True
        assert "alignment" in out_rec.output_json
        assert "verification_questions" in out_rec.output_json
        sub_id = sub.id
    finally:
        db.close()

    l_res = client.post("/login", data={"email": "teacher@univ.edu", "password": "password123"})
    assert l_res.status_code == 303
    cookie = l_res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie, domain="testserver")

    detail_res = client.get(f"/student/submissions/{sub_id}", headers={"Accept": "text/html"})
    assert detail_res.status_code == 200
    assert "A4 Honesty / Consistency Auditor" in detail_res.text
    assert "Review Priority" in detail_res.text
