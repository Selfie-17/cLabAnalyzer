from __future__ import annotations

import re
from typing import Any, Dict, List, Optional


class CrossStageTruthValidator:
    """
    Validates cross-stage consistency and truthfulness before a pipeline test run is marked COMPLETED.
    """

    @staticmethod
    def validate_pipeline_truth(stages: Dict[str, Any], submission_programs: List[Any]) -> None:
        # Build source line count mapping for submitted C files
        source_line_counts: Dict[str, int] = {}
        for p in submission_programs or []:
            prog_num = str(getattr(p, "program_number", 1))
            code = getattr(p, "source_code", "") or ""
            source_line_counts[prog_num] = max(1, len(code.splitlines()))

        # 1. Validate S0 Truthfulness
        s0_stage = stages.get("S0", {})
        s0_output = s0_stage.get("parsed_output")
        if isinstance(s0_output, list) and s0_output:
            for s0_item in s0_output:
                if not isinstance(s0_item, dict):
                    continue
                compiler_avail = s0_item.get("compiler_available", False)
                comp_status = s0_item.get("compiler_status")
                comp_info = s0_item.get("compilation", {}) if isinstance(s0_item.get("compilation"), dict) else {}
                tests_info = s0_item.get("tests", {}) if isinstance(s0_item.get("tests"), dict) else {}

                if not compiler_avail or comp_status == "GCC_NOT_AVAILABLE":
                    if comp_info.get("success") is True:
                        raise ValueError("Cross-stage validation failure: S0 reported GCC unavailable but claimed compilation success.")
                    if tests_info.get("passed", 0) > 0:
                        raise ValueError("Cross-stage validation failure: S0 reported GCC unavailable but claimed passed test vectors.")
                    for detail in tests_info.get("details", []):
                        if isinstance(detail, dict) and detail.get("actual_output") is not None:
                            if detail.get("actual_output") == detail.get("expected_output"):
                                raise ValueError("Cross-stage validation failure: S0 reported fake actual_output matching expected_output when GCC was unavailable.")

        # 2. Validate Downstream Contradiction in A9
        a9_stage = stages.get("A9", {})
        a9_output = a9_stage.get("parsed_output")
        if isinstance(a9_output, dict):
            for prog_summary in a9_output.get("program_summary_table", []):
                if isinstance(prog_summary, dict):
                    comp_text = prog_summary.get("compilation", "")
                    tests_text = prog_summary.get("tests_passed", "")
                    
                    # Inspect corresponding S0
                    prog_num = str(prog_summary.get("program_number", 1))
                    s0_item = {}
                    if isinstance(s0_output, list) and s0_output:
                        s0_item = s0_output[0] if isinstance(s0_output[0], dict) else {}

                    compiler_avail = s0_item.get("compiler_available", False)
                    comp_status = s0_item.get("compiler_status")
                    if not compiler_avail or comp_status == "GCC_NOT_AVAILABLE":
                        if "Clean" in comp_text or "GCC 0 Warnings" in comp_text:
                            raise ValueError(f"Cross-stage validation failure: A9 claimed '{comp_text}' when S0 reported GCC unavailable.")
                        if "Passed" in tests_text and not ("Unavailable" in tests_text or "0/" in tests_text):
                            raise ValueError(f"Cross-stage validation failure: A9 claimed '{tests_text}' when S0 test execution was unavailable.")

            # Validate line references in A9
            for ref in a9_output.get("line_references", []):
                match = re.search(r"Line\s+(\d+)", str(ref), re.IGNORECASE)
                if match:
                    line_num = int(match.group(1))
                    prog_match = re.search(r"Program\s+(\d+)", str(ref), re.IGNORECASE)
                    prog_key = prog_match.group(1) if prog_match else "1"
                    max_lines = source_line_counts.get(prog_key, 1000)
                    if line_num > max_lines or line_num < 1:
                        raise ValueError(f"Cross-stage validation failure: A9 referenced non-existent line {line_num} (source file has max {max_lines} lines).")

        # 3. Validate Telemetry & Execution Types
        for key, stage in stages.items():
            if not isinstance(stage, dict):
                continue
            exec_type = stage.get("execution_type")
            if exec_type == "DETERMINISTIC":
                telemetry = stage.get("provider_telemetry", {})
                if isinstance(telemetry, dict) and telemetry.get("provider") == "GeminiProvider":
                    raise ValueError(f"Cross-stage validation failure: Deterministic stage {key} contains Gemini provider telemetry.")
            elif exec_type in ("REAL_LLM", "REAL_VLM"):
                if stage.get("status") == "COMPLETED":
                    src = stage.get("source")
                    if src not in ("GeminiProvider", "RealA3OCRBackend", "A3 OCR backend"):
                        raise ValueError(f"Cross-stage validation failure: REAL stage {key} missing Gemini provider metadata.")
            elif key == "A3" and exec_type == "REAL_VLM" and stage.get("status") == "COMPLETED":
                req_meta = stage.get("request_metadata", {})
                if isinstance(req_meta, dict) and req_meta.get("has_images") is not True:
                    pdf_meta = stages.get("INPUT", {}).get("pdf_report", {})
                    if isinstance(pdf_meta, dict) and pdf_meta.get("uploaded_record_count", 0) > 0:
                        raise ValueError("Cross-stage validation failure: REAL_VLM A3 stage processed report pages but has_images is not true.")

        # 4. Validate P0 Skip
        p0_stage = stages.get("P0", {})
        if p0_stage.get("status") == "SKIPPED":
            if p0_stage.get("parsed_output") is not None:
                raise ValueError("Cross-stage validation failure: Skipped P0 stage contains non-null parsed_output.")
