from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient

from app.main import app, seed_demo_users
from app.models import Submission, ProgramSubmission, ReportPage, Student, LabRound, AgentRun, AgentOutput
from app.database.session import SessionLocal
from app.agents.context import AgentContext
from app.agents.a3_report_auditor import A3ReportAuditorAgent
from app.services.a3_service import run_a3_report_audit
from app.api.dependencies import SESSION_COOKIE_NAME

client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def test_a3_agent_execution_and_schema():
    agent = A3ReportAuditorAgent()
    context = AgentContext(
        submission_id="sub-test-a3",
        c_sources={1: "#include <stdio.h>\nint main() { return 0; }"},
        metadata={"report_pages": [{"page_number": 1, "image_path": "page1.jpg", "mapped_program_number": 1}]}
    )
    res = agent.run(context)

    assert res.agent_name == "A3_ReportAuditor"
    assert res.schema_valid is True
    assert res.quarantined is False
    assert res.structured_data["implementation_mode"] in {"SIMULATION", "REAL IMPLEMENTATION"}
    assert 0.0 <= res.structured_data["confidence"] <= 1.0
    assert "ocr_score" in res.structured_data
    assert "diagram_type" in res.structured_data
    assert "page_analyses" in res.structured_data
    assert res.structured_data["ocr_score"] >= 0


def test_a3_service_db_persistence_and_inspector():
    db = SessionLocal()
    try:
        student = db.query(Student).first()
        lab_round = db.query(LabRound).first()

        sub = Submission(
            student_id=student.id,
            lab_round_id=lab_round.id,
            submitted_at=datetime.now(timezone.utc),
            status="QUEUED"
        )
        db.add(sub)
        db.commit()

        prog = ProgramSubmission(
            submission_id=sub.id,
            program_number=1,
            source_code="#include <stdio.h>\nint main() { printf(\"A3 OCR Test\"); return 0; }",
            filename="a3_test.c"
        )
        db.add(prog)

        page = ReportPage(
            submission_id=sub.id,
            page_number=1,
            image_path="page1.jpg",
            mapped_program_number=1
        )
        db.add(page)
        db.commit()

        # Run A3 report audit service
        out_rec = run_a3_report_audit(db, sub.id)
        assert out_rec.id is not None
        assert out_rec.schema_valid is True
        assert "ocr_score" in out_rec.output_json
        assert "page_analyses" in out_rec.output_json

        sub_id = sub.id
    finally:
        db.close()

    # Login as Teacher and inspect submission detail page containing A3 tab
    l_res = client.post("/login", data={"email": "teacher@univ.edu", "password": "password123"})
    assert l_res.status_code == 303
    cookie = l_res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie, domain="testserver")

    detail_res = client.get(f"/student/submissions/{sub_id}", headers={"Accept": "text/html"})
    assert detail_res.status_code == 200
    assert "A3 Report &amp; Diagram OCR" in detail_res.text or "A3 Report & Diagram OCR" in detail_res.text
    assert "OCR Score" in detail_res.text
    assert "Implementation Mode" in detail_res.text
