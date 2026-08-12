import copy
import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.config.settings import settings
from app.database.session import SessionLocal
from app.models.domain import AgentOutput, AgentRun, ProblemPack, Submission, TestRun
from app.agents.trace import begin_agent_trace_capture, end_agent_trace_capture
from app.providers.trace import begin_trace_capture, end_trace_capture
from app.prompts.loader import get_agent_system_prompt
from app.services.a1_service import run_a1_standards_audit
from app.services.a2_service import run_a2_logic_audit
from app.services.a3_service import run_a3_report_audit
from app.services.a4_service import run_a4_honesty_audit
from app.services.a5_service import run_a5_concept_prober
from app.services.a6_service import run_a6_novelty_assessor
from app.services.a7_service import run_a7_capability_classifier
from app.services.a8_service import run_a8_viva_composer
from app.services.a9_service import run_a9_student_report
from app.services.a10_service import run_a10_classroom_diagnostician
from app.services.a11_service import run_a11_cross_class_comparator
from app.services.s0_analysis_service import run_s0_program_analysis

logger = logging.getLogger("test_pipeline_runner")
QUOTA_MARKERS = ("429", "RESOURCE_EXHAUSTED", "quota", "GenerateRequestsPerDayPerModel-FreeTier")


def sanitize_trace_data(obj: Any) -> Any:
    """Redact the configured secret from all persisted/downloadable trace fields."""
    import os
    import re
    api_keys = set()
    if getattr(settings, "GEMINI_API_KEY", None):
        api_keys.add(settings.GEMINI_API_KEY.strip())
    if os.environ.get("GEMINI_API_KEY"):
        api_keys.add(os.environ.get("GEMINI_API_KEY").strip())

    def _redact_str(s: str) -> str:
        for k in api_keys:
            if k:
                s = s.replace(k, "[REDACTED_API_KEY]")
        s = re.sub(r'AIzaSy[A-Za-z0-9_-]{33}', '[REDACTED_API_KEY]', s)
        s = re.sub(r'Bearer\s+[A-Za-z0-9._-]+', 'Bearer [REDACTED_API_KEY]', s, flags=re.IGNORECASE)
        return s

    if isinstance(obj, str):
        return _redact_str(obj)
    if isinstance(obj, dict):
        res = {}
        for k, v in obj.items():
            if isinstance(k, str) and k.lower() in ("gemini_api_key", "api_key", "authorization"):
                res[k] = "[REDACTED_API_KEY]"
            else:
                res[k] = sanitize_trace_data(v)
        return res
    if isinstance(obj, list):
        return [sanitize_trace_data(item) for item in obj]
    return obj


def compute_hash(data_str: str) -> str:
    return hashlib.sha256(data_str.encode("utf-8")).hexdigest() if data_str else ""


def _is_quota_error(exc: Exception) -> bool:
    return any(marker in str(exc) for marker in QUOTA_MARKERS)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _stage(stage: str, inputs: List[str], downstream: List[str], execution_type: str = "NOT_RUN", source: str = "", upstream: Optional[List[str]] = None) -> Dict[str, Any]:
    return {
        "stage": stage, "status": "NOT_RUN", "execution_type": execution_type, "source": source, "backend": source,
        "model": None, "start_time": None, "end_time": None, "duration_ms": None,
        "inputs_consumed": inputs, "actual_input_payload": None, "upstream_stage_ids": upstream or [], "input": None,
        "downstream_agents": downstream, "system_prompt": "",
        "dynamic_context": "", "request_metadata": {}, "raw_output": None, "raw_model_response": None,
        "parsed_output": None, "validation": "NOT_RUN", "schema_validation": "NOT_RUN", "retry_count": 0,
        "telemetry": {}, "provider_telemetry": {}, "error": None, "reason": "Awaiting execution.",
    }


def _agent_output(db: Session, submission_id: str, agent_name: str) -> Tuple[Dict[str, Any], bool, List[str]]:
    run = db.query(AgentRun).filter_by(submission_id=submission_id, agent_name=agent_name).order_by(AgentRun.started_at.desc()).first()
    if not run:
        return {}, True, []
    output = db.query(AgentOutput).filter_by(agent_run_id=run.id).first()
    output_json = output.output_json if output and isinstance(output.output_json, dict) else {}
    if run.status == "QUARANTINED" or (not output_json and agent_name in ("A1_StandardsAuditor", "A2_LogicAuditor", "A3_ReportAuditor")):
        return output_json, False, [f"Agent {agent_name} run was quarantined or failed schema validation."]
    return output_json, True, []


def _provider_fields(captured: List[Dict[str, Any]], fallback_type: str, fallback_source: str, model: str) -> Dict[str, Any]:
    if captured:
        last = captured[-1]
        has_images = bool(last.get("request_metadata", {}).get("has_images"))
        return {
            "execution_type": "REAL_VLM" if has_images else "REAL_LLM",
            "source": last.get("provider", "GeminiProvider"), "backend": last.get("provider", "GeminiProvider"), "model": last.get("model", model),
            "system_prompt": last.get("system_prompt", ""), "dynamic_context": last.get("dynamic_prompt", ""),
            "request_metadata": last.get("request_metadata", {}), "raw_output": last.get("raw_model_response"), "raw_model_response": last.get("raw_model_response"),
            "provider_telemetry": last.get("telemetry", {}), "retry_count": max(0, len(captured) - 1),
        }
    return {
        "execution_type": fallback_type,
        "source": fallback_source,
        "backend": fallback_source,
        "model": None if fallback_type == "DETERMINISTIC" else model,
        "provider_telemetry": {},
        "raw_model_response": None,
    }


def execute_test_pipeline_background(test_run_id: str, submission_id: str, deterministic_only: bool = False, retry_gemini_only: bool = False):
    """Execute the same services used by production and persist a truthful, reload-safe trace."""
    db: Session = SessionLocal()
    test_run = None
    stages: Dict[str, Any] = {}
    log_lines: List[str] = []

    def persist(*, run_status: str | None = None, completed: bool = False) -> None:
        # JSON is not mutable-tracked: always assign a fresh deep copy before commit.
        test_run.stages_json = sanitize_trace_data(copy.deepcopy(stages))
        test_run.trace_log = "\n".join(log_lines)
        if run_status:
            test_run.status = run_status
        if completed:
            test_run.completed_at = datetime.now(timezone.utc)
        db.commit()

    def transition(key: str, **changes: Any) -> None:
        stages[key].update(changes)
        persist()

    try:
        test_run = db.get(TestRun, test_run_id)
        submission = db.get(Submission, submission_id)
        if not test_run:
            return
        if not submission:
            test_run.status, test_run.completed_at, test_run.trace_log = "FAILED", datetime.now(timezone.utc), "Submission record not found"
            db.commit()
            return

        test_run.status = "RUNNING"
        submission.status = "PROCESSING"
        db.commit()
        log_lines.append(f"[{_now()}] Test run started for submission {submission_id}")

        definitions = [
            ("S0", "S0 Deterministic Analysis", ["C source files", "problem-pack test vectors"], ["A1", "A2", "A3", "A5"], "NOT_RUN", "S0"),
            ("P0", "P0 Problem Pack", ["existing problem-pack version"], ["S0", "A1-A11"], "NOT_RUN", "ProblemPackVersion"),
            ("A1", "A1 Standards Auditor", ["C source", "S0 facts"], ["A4", "A7"], "NOT_RUN", ""),
            ("A2", "A2 Logic Auditor", ["C source", "S0 facts"], ["A4", "A7", "A8"], "NOT_RUN", ""),
            ("A3", "A3 Report Auditor", ["uploaded report pages", "PyMuPDF pages when PDF"], ["A4"], "NOT_RUN", ""),
            ("A5", "A5 Concept Prober", ["A1", "A2", "S0 facts"], ["A7", "A8"], "NOT_RUN", "SimulationA5ConceptBackend"),
            ("A4", "A4 Honesty Auditor", ["A1", "A2", "A3", "S0 facts"], ["A6", "A7"], "NOT_RUN", "SimulationA4HonestyBackend"),
            ("A6", "A6 Novelty Assessor", ["A1", "A2", "A4", "problem pack"], ["A7"], "NOT_RUN", "SimulationA6NoveltyBackend"),
            ("A7", "A7 Capability Classifier", ["A1", "A2", "A4", "A6", "S0 facts"], ["A8", "A9", "A10"], "NOT_RUN", "SimulationA7CapabilityBackend"),
            ("A8", "A8 Viva Composer", ["A2", "A4", "A5", "A7"], [], "NOT_RUN", "SimulationA8VivaBackend"),
            ("A9", "A9 Student Report", ["A1", "A2", "A5", "A7"], [], "NOT_RUN", "SimulationA9StudentReportBackend"),
            ("A10", "A10 Classroom Diagnostician", ["class", "lab round"], ["A11"], "NOT_RUN", "SimulationA10ClassroomBackend"),
            ("A11", "A11 Cross-Class Comparator", ["lab round", "cohort aggregates"], [], "NOT_RUN", "SimulationA11CrossClassBackend"),
        ]
        existing_stages = copy.deepcopy(test_run.stages_json or {})
        stages = {key: _stage(name, inputs, downstream, execution_type, source) for key, name, inputs, downstream, execution_type, source in definitions}
        stages.update(existing_stages)

        stages["INPUT"] = {
            "stage": "Uploaded Test Input Inspection", "status": "COMPLETED", "execution_type": "DETERMINISTIC", "source": "upload service", "backend": "upload service",
            "model": None, "start_time": _now(), "end_time": _now(), "duration_ms": 0,
            "c_files": [{"filename": p.filename, "program_number": p.program_number, "size_bytes": len((p.source_code or "").encode()), "line_count": len((p.source_code or "").splitlines()), "sha256_hash": compute_hash(p.source_code or ""), "language": "C"} for p in submission.programs],
            "pdf_report": {"uploaded_record_count": len(submission.report_pages), "rendering_status": "DEFERRED_TO_A3" if submission.report_pages else "NO_PDF_UPLOADED", "pages": [{"page_number": r.page_number, "image_path": r.image_path, "mapped_program": r.mapped_program_number} for r in submission.report_pages]},
            "input": {"programs": [{"program_number": p.program_number, "filename": p.filename, "source_code": p.source_code} for p in submission.programs], "report_pages": [{"page_number": r.page_number, "image_path": r.image_path, "mapped_program_number": r.mapped_program_number} for r in submission.report_pages]},
            "parsed_output": {"c_files": [{"filename": p.filename, "program_number": p.program_number} for p in submission.programs], "report_pages": len(submission.report_pages)},
            "reason": "Files were accepted and indexed by the submission service.", "error": None,
        }
        persist()

        pack = db.get(ProblemPack, submission.lab_round.problem_pack_id) if submission.lab_round else None
        transition("P0", status="SKIPPED", execution_type="NOT_RUN", source="ProblemPackVersion", backend="ProblemPackVersion", model=None, parsed_output=None, input={"problem_pack_id": pack.id if pack else None, "current_version_id": pack.current_version_id if pack else None}, reason="Existing ProblemPackVersion supplied. P0 generation is not required for this evaluation.", end_time=_now())

        if not retry_gemini_only:
            started = time.time()
            from app.services.s0_analysis_service import S0AnalysisEngine
            s0_engine = S0AnalysisEngine()
            s0_exec_type = "REAL" if s0_engine.gcc_available else "DETERMINISTIC"
            s0_backend = "gcc" if s0_engine.gcc_available else "S0AnalysisEngine"
            transition("S0", status="RUNNING", execution_type=s0_exec_type, source="S0AnalysisEngine", backend=s0_backend, model=None, input={"programs": [{"program_number": program.program_number, "filename": program.filename, "source_code": program.source_code} for program in submission.programs]}, start_time=_now(), reason="Running static compilation and analysis.")
            try:
                results = [run_s0_program_analysis(db, program.id).static_json for program in submission.programs]
                transition("S0", status="COMPLETED", end_time=_now(), duration_ms=round((time.time()-started)*1000, 2), parsed_output=results, schema_validation="YES", reason="Deterministic static analysis completed.")
            except Exception as exc:
                transition("S0", status="FAILED", end_time=_now(), duration_ms=round((time.time()-started)*1000, 2), error=str(exc), reason="S0 failed; downstream stages are not safe to run.")
                for key in [x[0] for x in definitions if x[0] not in {"S0", "P0"}]:
                    transition(key, status="NOT_RUN", execution_type="NOT_RUN", reason="Blocked by S0 failure.")
                submission.status = "FAILED"
                persist(run_status="FAILED", completed=True)
                return

        if deterministic_only:
            for key in [x[0] for x in definitions if x[0] not in {"S0", "P0"}]:
                transition(key, status="NOT_RUN", execution_type="NOT_RUN", reason="Skipped because deterministic-only mode was requested.")
            submission.status = "COMPLETED"
            test_run.final_evaluation_json = _final_evaluation(submission_id, stages, submission.status)
            persist(run_status="COMPLETED", completed=True)
            return

        service_stages = [
            ("A1", "A1_StandardsAuditor", lambda: run_a1_standards_audit(db, submission_id), "REAL_LLM", "GeminiProvider"),
            ("A2", "A2_LogicAuditor", lambda: run_a2_logic_audit(db, submission_id), "REAL_LLM", "GeminiProvider"),
            ("A3", "A3_ReportAuditor", lambda: run_a3_report_audit(db, submission_id), "REAL_VLM", "RealA3OCRBackend"),
            ("A5", "A5_ConceptProber", lambda: run_a5_concept_prober(db, submission_id), "DETERMINISTIC", "SimulationA5ConceptBackend"),
            ("A4", "A4_HonestyAuditor", lambda: run_a4_honesty_audit(db, submission_id), "DETERMINISTIC", "SimulationA4HonestyBackend"),
            ("A6", "A6_NoveltyAssessor", lambda: run_a6_novelty_assessor(db, submission_id), "DETERMINISTIC", "SimulationA6NoveltyBackend"),
            ("A7", "A7_CapabilityClassifier", lambda: run_a7_capability_classifier(db, submission_id), "DETERMINISTIC", "SimulationA7CapabilityBackend"),
            ("A8", "A8_VivaComposer", lambda: run_a8_viva_composer(db, submission_id), "DETERMINISTIC", "SimulationA8VivaBackend"),
            ("A9", "A9_StudentReport", lambda: run_a9_student_report(db, submission_id), "DETERMINISTIC", "SimulationA9StudentReportBackend"),
        ]
        for index, (key, agent_name, service, fallback_type, fallback_source) in enumerate(service_stages):
            started = time.time()
            transition(key, status="RUNNING", start_time=_now(), reason=f"Executing the production {agent_name} service.")
            token = begin_trace_capture()
            agent_token = begin_agent_trace_capture()
            try:
                service()
                captured = end_trace_capture(token)
                token = None
                agent_captured = end_agent_trace_capture(agent_token)
                agent_token = None
                output, success, agent_errors = _agent_output(db, submission_id, agent_name)
                if not success:
                    raise ValueError(f"Gemini Vision response failed A3 schema validation: {'; '.join(agent_errors)}" if key == "A3" else f"Production service {agent_name} failed schema validation: {'; '.join(agent_errors)}")

                fields = _provider_fields(captured, fallback_type, fallback_source, getattr(settings, f"{key}_MODEL", settings.GEMINI_MODEL))
                agent_trace = agent_captured[-1] if agent_captured else {}
                if agent_trace:
                    fields["input"] = agent_trace.get("input")
                    fields["schema_validation"] = agent_trace.get("schema_validation", "NO")
                    fields["validation_errors"] = agent_trace.get("validation_errors", [])
                    fields["agent_raw_output"] = agent_trace.get("agent_raw_output")
                    fields["agent_telemetry"] = agent_trace.get("telemetry", {})
                    fields["retry_count"] = max(fields.get("retry_count", 0), agent_trace.get("retry_count", 0))

                if key == "A3":
                    if output.get("implementation_mode") == "SIMULATION":
                        fields.update(execution_type="SIMULATION", source="SimulationA3OCRBackend", backend="SimulationA3OCRBackend", model=None)
                    else:
                        fields.update(execution_type="REAL_VLM", source="GeminiProvider", backend="RealA3OCRBackend", model=getattr(settings, "A3_MODEL", "gemini-3.6-flash"))
                elif fallback_type == "DETERMINISTIC":
                    fields.update(execution_type="DETERMINISTIC", source=output.get("backend_name", fallback_source), backend=output.get("backend_name", fallback_source), model=None, provider_telemetry={}, raw_model_response=None)

                transition(key, status="COMPLETED", end_time=_now(), duration_ms=round((time.time()-started)*1000, 2), parsed_output=output, reason="Production service completed.", **fields)
            except Exception as exc:
                captured = end_trace_capture(token) if token is not None else []
                if agent_token is not None:
                    end_agent_trace_capture(agent_token)
                fields = _provider_fields(captured, fallback_type, fallback_source, getattr(settings, f"{key}_MODEL", settings.GEMINI_MODEL))
                if key == "A3":
                    fields.update(execution_type="REAL_VLM", source="GeminiProvider", backend="RealA3OCRBackend")
                
                if _is_quota_error(exc):
                    if key == "A3":
                        fields.update(execution_type="REAL_VLM", source="GeminiProvider", backend="RealA3OCRBackend")
                    else:
                        fields.update(execution_type="REAL_LLM", source="GeminiProvider", backend="GeminiProvider")
                    transition(key, status="RATE_LIMITED", end_time=_now(), duration_ms=round((time.time()-started)*1000, 2), error=str(exc), reason="Execution stopped by provider quota/rate limit; no fallback was used.", **fields)
                    for remaining in [name for name, *_ in service_stages[index+1:]] + ["A10", "A11"]:
                        transition(remaining, status="NOT_RUN", execution_type="NOT_RUN", reason=f"Blocked by {key} rate limit.")
                    test_run.final_evaluation_json = {"status": "RATE_LIMITED", "failed_stage": key, "submission_id": submission_id}
                    persist(run_status="RATE_LIMITED", completed=True)
                    return

                transition(key, status="FAILED", end_time=_now(), duration_ms=round((time.time()-started)*1000, 2), error=str(exc), reason="Gemini Vision response failed A3 schema validation." if key == "A3" else f"Production service {agent_name} failed: {exc}", **fields)
                for remaining in [name for name, *_ in service_stages[index+1:]] + ["A10", "A11"]:
                    transition(remaining, status="NOT_RUN", execution_type="NOT_RUN", reason=f"Blocked by {key} failure.")
                submission.status = "FAILED"
                persist(run_status="FAILED", completed=True)
                return

        # Aggregate services have different existing interfaces and are executed only with a real lab round.
        if submission.lab_round:
            for key, call in (("A10", lambda: run_a10_classroom_diagnostician(db, submission.lab_round.class_id, submission.lab_round_id)), ("A11", lambda: run_a11_cross_class_comparator(db, submission.lab_round_id))):
                started = time.time()
                bk = "SimulationA10ClassroomBackend" if key == "A10" else "SimulationA11CrossClassBackend"
                transition(key, status="RUNNING", execution_type="DETERMINISTIC", source=bk, backend=bk, model=None, input={"class_id": submission.lab_round.class_id, "lab_round_id": submission.lab_round_id} if key == "A10" else {"lab_round_id": submission.lab_round_id}, start_time=_now(), reason="Executing production aggregate analytics service.")
                try:
                    result = call()
                    parsed = result.concept_health_json if key == "A10" else result.analytics_json
                    backend = parsed.get("backend_name", bk) if isinstance(parsed, dict) else bk
                    transition(key, status="COMPLETED", execution_type="DETERMINISTIC", source=backend, backend=backend, model=None, end_time=_now(), duration_ms=round((time.time()-started)*1000, 2), parsed_output=parsed, schema_validation="YES", reason="Production aggregate analytics service completed.")
                except Exception as exc:
                    transition(key, status="FAILED", execution_type="DETERMINISTIC", source=bk, backend=bk, model=None, end_time=_now(), duration_ms=round((time.time()-started)*1000, 2), error=str(exc), reason=f"Aggregate service {key} failed.")
        else:
            for key in ("A10", "A11"):
                transition(key, status="NOT_RUN", execution_type="NOT_RUN", parsed_output=None, reason="No lab round is available for aggregate analytics.")

        a7, a4, a6 = (stages["A7"].get("parsed_output") or {}), (stages["A4"].get("parsed_output") or {}), (stages["A6"].get("parsed_output") or {})
        review = a7.get("human_confirmation_required", False) or a7.get("capability_band") == "Pro" or a4.get("review_priority") == "HIGH" or a6.get("novelty_classification") == "novel"
        submission.status = "HUMAN_REVIEW" if review else "COMPLETED"

        # Validate cross-stage truthfulness before completing test run
        from app.services.cross_stage_truth_validator import CrossStageTruthValidator
        CrossStageTruthValidator.validate_pipeline_truth(stages, submission.programs)

        test_run.final_evaluation_json = _final_evaluation(submission_id, stages, submission.status)
        persist(run_status="COMPLETED", completed=True)
    except Exception as exc:
        logger.exception("Fatal test pipeline error")
        if test_run:
            test_run.status = "RATE_LIMITED" if _is_quota_error(exc) else "FAILED"
            test_run.completed_at = datetime.now(timezone.utc)
            test_run.trace_log = "\n".join(log_lines + [f"[{_now()}] Fatal error: {exc}"])
            test_run.stages_json = sanitize_trace_data(copy.deepcopy(stages))
            db.commit()
    finally:
        db.close()


def _final_evaluation(submission_id: str, stages: Dict[str, Any], submission_status: Any) -> Dict[str, Any]:
    outputs = {key: stages.get(key, {}).get("parsed_output") for key in ("S0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10", "A11")}
    return {
        "submission_id": submission_id, "submission_status": getattr(submission_status, "value", submission_status),
        "status": "COMPLETED", "evaluated_at": _now(),
        "student_visible": {key: outputs[key] for key in ("S0", "A1", "A2", "A3", "A7", "A9")},
        "teacher_only": {key: outputs[key] for key in ("A4", "A5", "A6", "A8", "A10", "A11")},
    }
