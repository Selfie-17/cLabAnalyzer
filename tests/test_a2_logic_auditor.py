from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient

from app.main import app, seed_demo_users
from app.models import Submission, ProgramSubmission, Student, LabRound, AgentRun, AgentOutput
from app.database.session import SessionLocal
from app.agents.context import AgentContext
from app.agents.a2_logic_auditor import A2LogicAuditorAgent
from app.services.a2_service import run_a2_logic_audit
from app.api.dependencies import SESSION_COOKIE_NAME

client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def test_a2_agent_execution_and_schema():
    agent = A2LogicAuditorAgent()
    context = AgentContext(
        submission_id="sub-test-456",
        c_sources={1: "#include <stdio.h>\nint main() { return 0; }"}
    )
    res = agent.run(context)

    assert res.agent_name == "A2_LogicAuditor"
    assert res.schema_valid is True
    assert res.quarantined is False
    assert "logic_score" in res.structured_data
    assert "algorithm_correctness" in res.structured_data
    assert res.structured_data["logic_score"] >= 0


def test_a2_service_db_persistence_and_inspector():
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
            source_code="#include <stdio.h>\nint main() { printf(\"A2 Audit Test\"); return 0; }",
            filename="a2_test.c"
        )
        db.add(prog)
        db.commit()

        # Run A2 logic audit service
        out_rec = run_a2_logic_audit(db, sub.id)
        assert out_rec.id is not None
        assert out_rec.schema_valid is True
        assert "logic_score" in out_rec.output_json

        sub_id = sub.id
    finally:
        db.close()

    # Login as Teacher and inspect submission detail page containing A2 tab
    l_res = client.post("/login", data={"email": "teacher@univ.edu", "password": "password123"})
    assert l_res.status_code == 303
    cookie = l_res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie, domain="testserver")

    detail_res = client.get(f"/student/submissions/{sub_id}", headers={"Accept": "text/html"})
    assert detail_res.status_code == 200
    assert "A2 Logic Audit" in detail_res.text
