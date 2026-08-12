import json
import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
from sqlalchemy.orm import Session

from app.models.domain import Submission, ProgramSubmission, ReportPage, ProblemPack, LabRound, Student, TestRun, ClassGroup
from app.database.session import SessionLocal
from app.services.test_pipeline_runner import execute_test_pipeline_background, sanitize_trace_data, _final_evaluation
from app.providers.base import BaseModelProvider


from app.providers.trace import record_provider_trace

class DummyGeminiProvider(BaseModelProvider):
    def generate(self, prompt, model, schema=None, images=None, system_prompt=None):
        if schema and schema.__name__ == "A3PageAnalysis":
            res = {
                "page_number": 1,
                "implementation_mode": "REAL IMPLEMENTATION",
                "transcription": "Verbatim handwritten transcription from Gemini Vision",
                "program": "Program 1",
                "aim": "Demonstrate binary search algorithm in C",
                "algorithm": "Binary search with sequential array halving",
                "output": "Element found at index 3",
                "diagrams": ["FLOWCHART"],
                "ambiguities": [],
                "confidence": 0.95,
                "image_path": "page1.png",
                "_telemetry": {
                    "provider": "GeminiProvider",
                    "configured_model": model,
                    "actual_model": model,
                    "http_success": True,
                    "mock_or_real": "real",
                    "execution_time_ms": 120.0
                }
            }
        elif schema and schema.__name__ == "A1StandardsOutputSchema":
            res = {
                "style_score": 92,
                "safety_score": 95,
                "maintainability": "EXCELLENT",
                "standards_issues": [],
                "line_specific_corrections": []
            }
        elif schema and schema.__name__ == "A2LogicOutputSchema":
            res = {
                "logic_score": 95,
                "algorithm_correctness": "CORRECT",
                "edge_case_handling": [],
                "logical_flaws": [],
                "complexity_analysis": {
                    "time_complexity": "O(log N)",
                    "space_complexity": "O(1)",
                    "optimal_time_complexity": "O(log N)",
                    "optimal_space_complexity": "O(1)"
                }
            }
        else:
            res = {"raw_output": "Real model response"}

        record_provider_trace({
            "provider": "GeminiProvider",
            "model": model,
            "system_prompt": system_prompt or "",
            "dynamic_prompt": prompt,
            "request_metadata": {"has_images": bool(images), "schema": schema.__name__ if schema else None},
            "raw_model_response": json.dumps(res),
            "parsed_response": res,
            "schema_validation": "YES" if schema else "N/A",
            "retry_count": 0,
            "telemetry": {
                "provider": "GeminiProvider",
                "configured_model": model,
                "actual_model": model,
                "http_success": True,
                "mock_or_real": "real",
                "execution_time_ms": 120.0,
            },
        })
        return res


def _setup_test_environment(db: Session):
    student = db.query(Student).first()
    if not student:
        student = Student(student_identifier="S1001", name="Test Student", email="student@test.com")
        db.add(student)
        db.commit()
        db.refresh(student)

    pack = db.query(ProblemPack).first()
    if not pack:
        pack = ProblemPack(title="Truthful Test Pack", code="PP-TRUTHFUL")
        db.add(pack)
        db.commit()
        db.refresh(pack)

    class_group = db.query(ClassGroup).first()
    if not class_group:
        class_group = ClassGroup(name="Truthful Class", code="TRUTH101", academic_term="Fall 2026")
        db.add(class_group)
        db.commit()
        db.refresh(class_group)

    lab_round = db.query(LabRound).filter_by(problem_pack_id=pack.id).first()
    if not lab_round:
        lab_round = LabRound(
            class_id=class_group.id,
            title="Truthful Test Round",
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
        status="QUEUED"
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)

    prog = ProgramSubmission(
        submission_id=sub.id,
        program_number=1,
        source_code="#include <stdio.h>\nint main() { printf(\"Truthful Test\\n\"); return 0; }",
        filename="program1.c"
    )
    db.add(prog)

    rep = ReportPage(
        submission_id=sub.id,
        page_number=1,
        image_path="mock_page1.png",
        mapped_program_number=1
    )
    db.add(rep)
    db.commit()

    test_run = TestRun(
        title="Truthful Pipeline Run Test",
        status="RUNNING",
        started_at=datetime.now(timezone.utc),
        input_meta_json={"submission_id": sub.id},
        stages_json={},
        trace_log=""
    )
    db.add(test_run)
    db.commit()
    db.refresh(test_run)

    return test_run.id, sub.id


def test_1_full_gemini_run():
    db = SessionLocal()
    try:
        tr_id, sub_id = _setup_test_environment(db)
        with patch("app.services.a3_ocr.get_model_provider", return_value=DummyGeminiProvider()):
            with patch("app.agents.a1_standards_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                with patch("app.agents.a2_logic_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                    execute_test_pipeline_background(tr_id, sub_id)

        test_run = db.get(TestRun, tr_id)
        stages = test_run.stages_json

        assert stages["A1"]["execution_type"] == "REAL_LLM"
        assert stages["A2"]["execution_type"] == "REAL_LLM"

        a3 = stages["A3"]
        assert a3["execution_type"] == "REAL_VLM"
        assert a3["source"] in ("GeminiProvider", "A3 OCR backend")
        assert a3["backend"] in ("RealA3OCRBackend", "GeminiProvider")
        assert a3["request_metadata"].get("has_images") is True
        assert "[SIMULATION]" not in str(a3["parsed_output"])
        assert a3["status"] == "COMPLETED"
    finally:
        db.close()


def test_2_gemini_429_during_a3():
    db = SessionLocal()
    try:
        tr_id, sub_id = _setup_test_environment(db)
        mock_provider = MagicMock()
        mock_provider.generate.side_effect = Exception("429 RESOURCE_EXHAUSTED Quota Exceeded")

        with patch("app.services.a3_ocr.get_model_provider", return_value=mock_provider):
            with patch("app.agents.a1_standards_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                with patch("app.agents.a2_logic_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                    execute_test_pipeline_background(tr_id, sub_id)

        test_run = db.get(TestRun, tr_id)
        stages = test_run.stages_json

        assert test_run.status == "RATE_LIMITED"
        assert stages["A3"]["status"] == "RATE_LIMITED"
        assert stages["A3"]["execution_type"] == "REAL_VLM"
        assert "[SIMULATION]" not in str(stages["A3"]["parsed_output"])
        assert stages["A4"]["status"] == "NOT_RUN"
        assert stages["A5"]["status"] == "NOT_RUN"
    finally:
        db.close()


def test_3_gemini_invalid_json_during_a3():
    db = SessionLocal()
    try:
        tr_id, sub_id = _setup_test_environment(db)
        mock_provider = MagicMock()
        mock_provider.generate.return_value = {"error": "Invalid output format from model"}

        with patch("app.services.a3_ocr.get_model_provider", return_value=mock_provider):
            with patch("app.agents.a1_standards_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                with patch("app.agents.a2_logic_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                    execute_test_pipeline_background(tr_id, sub_id)

        test_run = db.get(TestRun, tr_id)
        stages = test_run.stages_json

        assert test_run.status == "FAILED"
        assert stages["A3"]["status"] == "FAILED"
        assert stages["A3"]["execution_type"] == "REAL_VLM"
        assert "SimulationA3OCRBackend" not in stages["A3"]["backend"]
        assert stages["A4"]["status"] == "NOT_RUN"
    finally:
        db.close()


def test_4_existing_problem_pack():
    db = SessionLocal()
    try:
        tr_id, sub_id = _setup_test_environment(db)
        with patch("app.services.a3_ocr.get_model_provider", return_value=DummyGeminiProvider()):
            with patch("app.agents.a1_standards_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                with patch("app.agents.a2_logic_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                    execute_test_pipeline_background(tr_id, sub_id)

        test_run = db.get(TestRun, tr_id)
        p0 = test_run.stages_json["P0"]

        assert p0["status"] == "SKIPPED"
        assert p0["execution_type"] == "NOT_RUN"
        assert p0["parsed_output"] is None
        assert "Existing ProblemPackVersion supplied" in p0["reason"]
    finally:
        db.close()


def test_5_deterministic_stage():
    db = SessionLocal()
    try:
        tr_id, sub_id = _setup_test_environment(db)
        with patch("app.services.a3_ocr.get_model_provider", return_value=DummyGeminiProvider()):
            with patch("app.agents.a1_standards_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                with patch("app.agents.a2_logic_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                    execute_test_pipeline_background(tr_id, sub_id)

        test_run = db.get(TestRun, tr_id)
        a5 = test_run.stages_json["A5"]

        assert a5["execution_type"] == "DETERMINISTIC"
        assert a5["model"] is None
        assert a5["provider_telemetry"] == {}
        assert a5["raw_model_response"] is None
    finally:
        db.close()


def test_6_browser_reload_preserves_stages():
    db = SessionLocal()
    try:
        tr_id, sub_id = _setup_test_environment(db)
        with patch("app.services.a3_ocr.get_model_provider", return_value=DummyGeminiProvider()):
            with patch("app.agents.a1_standards_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                with patch("app.agents.a2_logic_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                    execute_test_pipeline_background(tr_id, sub_id)

        # Simulate fresh DB read (e.g. after page refresh)
        db.expire_all()
        reloaded_tr = db.get(TestRun, tr_id)
        stages = reloaded_tr.stages_json

        expected_stages = ["INPUT", "S0", "P0", "A1", "A2", "A3", "A5", "A4", "A6", "A7", "A8", "A9"]
        for st in expected_stages:
            assert st in stages
            assert "status" in stages[st]
            assert "parsed_output" in stages[st]
    finally:
        db.close()


def test_7_final_evaluation_exact_outputs():
    db = SessionLocal()
    try:
        tr_id, sub_id = _setup_test_environment(db)
        with patch("app.services.a3_ocr.get_model_provider", return_value=DummyGeminiProvider()):
            with patch("app.agents.a1_standards_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                with patch("app.agents.a2_logic_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                    execute_test_pipeline_background(tr_id, sub_id)

        test_run = db.get(TestRun, tr_id)
        fe = test_run.final_evaluation_json
        stages = test_run.stages_json

        for key in ("S0", "A1", "A2", "A3", "A7", "A9"):
            assert fe["student_visible"][key] == stages[key]["parsed_output"]

        for key in ("A4", "A5", "A6", "A8"):
            assert fe["teacher_only"][key] == stages[key]["parsed_output"]
    finally:
        db.close()


def test_8_secret_scanning_redaction():
    sample_trace = {
        "gemini_api_key": "AIzaSySecretKey123456789012345678901234",
        "nested": {
            "error": "Failed with key AIzaSySecretKey123456789012345678901234",
            "header": "Bearer AIzaSySecretKey123456789012345678901234"
        }
    }
    sanitized = sanitize_trace_data(sample_trace)
    dumped = json.dumps(sanitized)

    assert "AIzaSySecretKey123456789012345678901234" not in dumped
    assert "[REDACTED_API_KEY]" in dumped


def test_9_gcc_unavailable_cannot_produce_successful_compilation():
    from app.services.s0_analysis_service import S0AnalysisEngine
    engine = S0AnalysisEngine()
    res = engine._simulation_compile(
        source_code="int main(void) { return 0; }",
        test_vectors=[{"input": "", "expected_output": "Index: 3"}]
    )
    assert res["compiler_available"] is False
    assert res["compiler_status"] == "GCC_NOT_AVAILABLE"
    assert res["compilation"]["success"] is False
    assert res["compilation"]["execution_type"] == "STATIC_AST_ANALYSIS"
    assert res["tests"]["passed"] == 0
    assert res["tests"]["execution_type"] == "UNAVAILABLE"
    assert res["tests"]["details"][0]["actual_output"] is None


def test_10_a9_matches_s0_gcc_unavailability():
    db = SessionLocal()
    try:
        tr_id, sub_id = _setup_test_environment(db)
        with patch("app.services.a3_ocr.get_model_provider", return_value=DummyGeminiProvider()):
            with patch("app.agents.a1_standards_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                with patch("app.agents.a2_logic_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                    execute_test_pipeline_background(tr_id, sub_id)

        test_run = db.get(TestRun, tr_id)
        a9 = test_run.stages_json["A9"]["parsed_output"]
        prog_summary = a9["program_summary_table"][0]

        assert "GCC Not Available" in prog_summary["compilation"]
        assert "Unavailable" in prog_summary["tests_passed"] or "0/" in prog_summary["tests_passed"]
    finally:
        db.close()


def test_11_a9_line_references_within_source_bounds():
    db = SessionLocal()
    try:
        tr_id, sub_id = _setup_test_environment(db)
        sub = db.get(Submission, sub_id)
        sub.programs[0].source_code = "int main(void) { return 0; }" # 1 line total
        db.commit()

        with patch("app.services.a3_ocr.get_model_provider", return_value=DummyGeminiProvider()):
            with patch("app.agents.a1_standards_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                with patch("app.agents.a2_logic_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                    execute_test_pipeline_background(tr_id, sub_id)

        test_run = db.get(TestRun, tr_id)
        a9 = test_run.stages_json["A9"]["parsed_output"]
        for ref in a9["line_references"]:
            import re
            m = re.search(r"Line\s+(\d+)", ref)
            if m:
                assert int(m.group(1)) <= 1
    finally:
        db.close()


def test_12_a8_viva_questions_reference_code_symbols():
    db = SessionLocal()
    try:
        tr_id, sub_id = _setup_test_environment(db)
        sub = db.get(Submission, sub_id)
        sub.programs[0].source_code = "#include <stdio.h>\nint calculate_sum() { int total = 10; return total; }\nint main() { return calculate_sum(); }"
        db.commit()

        with patch("app.services.a3_ocr.get_model_provider", return_value=DummyGeminiProvider()):
            with patch("app.agents.a1_standards_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                with patch("app.agents.a2_logic_auditor.get_model_provider", return_value=DummyGeminiProvider()):
                    execute_test_pipeline_background(tr_id, sub_id)

        test_run = db.get(TestRun, tr_id)
        a8 = test_run.stages_json["A8"]["parsed_output"]
        all_q = json.dumps(a8["all_questions"])

        assert "calculate_sum" in all_q or "main" in all_q
        assert "Program 1:" in all_q
    finally:
        db.close()


def test_13_a10_a11_empty_analytics_when_no_db_data():
    from app.agents.a10_classroom_diagnostician import A10ClassroomDiagnosticianAgent
    from app.agents.a11_cross_class_comparator import A11CrossClassComparatorAgent
    from app.agents.context import AgentContext

    db = SessionLocal()
    try:
        ctx = AgentContext(submission_id="test", lab_round_id="NON_EXISTENT_ROUND", db=db)
        a10_res = A10ClassroomDiagnosticianAgent().run(ctx)
        a11_res = A11CrossClassComparatorAgent().run(ctx)

        assert a10_res.structured_data["concept_health"] == {}
        assert a10_res.structured_data["at_risk_students"] == []
        assert "No submission records" in a10_res.structured_data["notes"][0]

        assert a11_res.structured_data["cohort_concept_health"] == {}
        assert a11_res.structured_data["band_distribution"] == {"Basic": 0, "Intermediate": 0, "Pro": 0}
        assert "No submission records" in a11_res.structured_data["notes"][0]
    finally:
        db.close()

