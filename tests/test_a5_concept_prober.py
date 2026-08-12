from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.dependencies import SESSION_COOKIE_NAME
from app.agents.a5_concept_prober import A5ConceptProberAgent
from app.agents.context import AgentContext
from app.database.session import SessionLocal
from app.main import app, seed_demo_users
from app.models import LabRound, ProgramSubmission, ReportPage, Student, Submission
from app.services.a5_service import run_a5_concept_prober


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
            source_code="#include <stdio.h>\nint main() { for (int i = 0; i < 3; ++i) printf(\"%d\", i); return 0; }",
            filename="a5_test.c",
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


def test_a5_agent_schema_and_question_limit():
    agent = A5ConceptProberAgent()
    context = AgentContext(
        submission_id="sub-a5",
        c_sources={1: "#include <stdio.h>\nint main() { for (int i = 0; i < 3; ++i) printf(\"%d\", i); return 0; }"},
        previous_agent_outputs={
            "A1_StandardsAuditor": {"style_score": 70},
            "A2_LogicAuditor": {"algorithm_correctness": "PARTIALLY_CORRECT"},
            "A4_HonestyAuditor": {"divergence": [{"source": "S0"}]},
        },
    )

    result = agent.run(context)

    assert result.agent_name == "A5_ConceptProber"
    assert result.schema_valid is True
    assert result.quarantined is False
    assert result.structured_data["teacher_only"] is True
    assert 0 < result.structured_data["question_count"] <= 6
    assert len(result.structured_data["questions"]) == result.structured_data["question_count"]
    for question in result.structured_data["questions"]:
        assert set(question.keys()) >= {"question", "expected_answer", "concept", "code_reference"}


def test_a5_service_and_teacher_view_rendering():
    db = SessionLocal()
    try:
        sub = _build_submission(db)
        out_rec = run_a5_concept_prober(db, sub.id)
        assert out_rec.id is not None
        assert out_rec.schema_valid is True
        assert "questions" in out_rec.output_json
        sub_id = sub.id
    finally:
        db.close()

    l_res = client.post("/login", data={"email": "teacher@univ.edu", "password": "password123"})
    assert l_res.status_code == 303
    cookie = l_res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie, domain="testserver")

    detail_res = client.get(f"/student/submissions/{sub_id}", headers={"Accept": "text/html"})
    assert detail_res.status_code == 200
    assert "A5 Concept Prober" in detail_res.text
    assert "Personalized Questions" in detail_res.text
