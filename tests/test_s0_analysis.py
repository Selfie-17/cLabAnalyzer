import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient

from app.main import app, seed_demo_users
from app.models import Submission, ProgramSubmission, StaticAnalysis, Student, LabRound
from app.database.session import SessionLocal
from app.services.s0_analysis_service import (
    S0AnalysisEngine, calculate_jaccard_similarity, compute_ast_complexity_metrics, run_s0_program_analysis
)
from app.api.dependencies import SESSION_COOKIE_NAME

client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def test_ast_complexity_and_similarity_metrics():
    c_code = """
    #include <stdio.h>
    int binarySearch(int arr[], int l, int r, int x) {
        while (l <= r) {
            int m = l + (r - l) / 2;
            if (arr[m] == x) return m;
            if (arr[m] < x) l = m + 1;
            else r = m - 1;
        }
        return -1;
    }
    """
    metrics = compute_ast_complexity_metrics(c_code)
    assert metrics["loc"] > 5
    assert metrics["function_count"] >= 1
    assert metrics["cyclomatic_complexity"] >= 3
    assert metrics["max_nesting_depth"] >= 2

    # Similarity test
    sim_identical = calculate_jaccard_similarity(c_code, c_code)
    assert sim_identical == 1.0

    different_code = "int add(int a, int b) { return a + b; }"
    sim_diff = calculate_jaccard_similarity(c_code, different_code)
    assert sim_diff < 0.5


def test_s0_analysis_engine_execution():
    engine = S0AnalysisEngine()
    valid_c = "#include <stdio.h>\nint main() { printf(\"Index: 3\"); return 0; }"
    test_vectors = [{"input": "10\n", "expected_output": "Index: 3"}]

    res = engine.compile_and_test(valid_c, test_vectors=test_vectors, canonical_code=valid_c)
    assert "mode" in res
    if engine.gcc_available:
        assert res["compilation"]["success"] is True
        assert res["tests"]["passed"] == 1
    else:
        assert res["compilation"]["success"] is False
        assert res["tests"]["passed"] == 0
        assert res["compiler_status"] == "GCC_NOT_AVAILABLE"
    assert res["ast_metrics"]["loc"] > 0
    assert res["similarity"]["jaccard_baseline"] == 1.0


def test_s0_analysis_persistence_and_routes():
    db = SessionLocal()
    try:
        student = db.query(Student).first()
        lab_round = db.query(LabRound).first()

        # Create dummy submission and program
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
            source_code="#include <stdio.h>\nint main() { printf(\"Index: 3\"); return 0; }",
            filename="prog1.c"
        )
        db.add(prog)
        db.commit()

        # Run analysis service
        static_rec = run_s0_program_analysis(db, prog.id)
        engine = S0AnalysisEngine()
        assert static_rec.id is not None
        assert static_rec.compilation_status is engine.gcc_available
        assert "compilation" in static_rec.static_json

        prog_id = prog.id
    finally:
        db.close()

    # Login as Teacher and test web inspector route
    t_res = client.post("/login", data={"email": "teacher@univ.edu", "password": "password123"})
    t_cookie = t_res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, t_cookie)

    report_res = client.get(f"/teacher/program/{prog_id}/static-analysis")
    assert report_res.status_code == 200
    assert "S0 Deterministic Analysis" in report_res.text
    assert "Compiler Log &amp; Warnings" in report_res.text
    assert "prog1.c" in report_res.text
