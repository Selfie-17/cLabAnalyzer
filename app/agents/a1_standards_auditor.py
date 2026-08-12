import json
from typing import List, Dict, Any, Tuple
from pydantic import BaseModel, Field, ValidationError

from app.config.settings import settings
from app.agents.base import BaseAgent
from app.agents.context import AgentContext
from app.agents.registry import AgentRegistry
from app.providers.factory import get_model_provider
from app.services.prompt_security import PromptSecurityService


from typing import Optional


class DimensionScore(BaseModel):
    score: int = Field(ge=0, le=4, description="Dimension score 0-4")
    evidence: List[str] = Field(default_factory=list, description="Line citations e.g. ['L5', 'L6']")
    note: str = Field(default="", description="Observation note")


class DimensionsDict(BaseModel):
    D1_naming: DimensionScore = Field(default_factory=lambda: DimensionScore(score=2, note="Default naming score"))
    D2_structure: DimensionScore = Field(default_factory=lambda: DimensionScore(score=2, note="Default structure score"))
    D3_formatting: DimensionScore = Field(default_factory=lambda: DimensionScore(score=2, note="Default formatting score"))
    D4_comments: DimensionScore = Field(default_factory=lambda: DimensionScore(score=2, note="Default comments score"))
    D5_input_robustness: DimensionScore = Field(default_factory=lambda: DimensionScore(score=2, note="Default robustness score"))
    D6_memory: Optional[DimensionScore] = None
    D7_standards: DimensionScore = Field(default_factory=lambda: DimensionScore(score=2, note="Default standards score"))
    D8_output: DimensionScore = Field(default_factory=lambda: DimensionScore(score=2, note="Default output score"))


class StandardsIssue(BaseModel):
    line_number: int = Field(default=1, description="Line number in C source code")
    issue_type: str = Field(default="STYLE", description="Issue category (e.g. STYLE, SAFETY, MISRA)")
    message: str = Field(default="", description="Description of standards violation")
    severity: str = Field(default="LOW", description="Severity level (LOW, MEDIUM, HIGH, CRITICAL)")


class LineCorrection(BaseModel):
    line_number: int = Field(default=1, description="Line number needing correction")
    original_line: str = Field(default="", description="Existing C source line")
    suggested_fix: str = Field(default="", description="Recommended C source correction")
    rationale: str = Field(default="", description="Technical rationale for the correction")


class A1StandardsOutputSchema(BaseModel):
    agent: str = Field(default="A1", description="Agent identifier")
    program_id: Optional[int] = Field(default=None, description="Program ID evaluated")
    dimensions: Optional[DimensionsDict] = Field(default_factory=DimensionsDict, description="8 audit dimensions D1-D8")
    standards_score_pct: int = Field(default=75, ge=0, le=100, description="Overall standards score percentage (0-100)")
    legacy_turbo_c_habits: List[str] = Field(default_factory=list, description="List of legacy Turbo-C habits detected")
    fix_hints: List[str] = Field(default_factory=list, description="Actionable fix hints")
    top_three_for_student: List[str] = Field(default_factory=list, description="Top 3 priorities for student")
    confidence: str = Field(default="high", description="Confidence level")
    disputes: List[str] = Field(default_factory=list, description="Disputes if any")

    # Legacy fields for backward compatibility
    style_score: int = Field(default=75, ge=0, le=100, description="Code formatting and style score (0-100)")
    safety_score: int = Field(default=75, ge=0, le=100, description="Memory safety and pointer hygiene score (0-100)")
    maintainability: str = Field(default="GOOD", description="Maintainability index: EXCELLENT, GOOD, NEEDS_IMPROVEMENT, POOR")
    standards_issues: List[StandardsIssue] = Field(default_factory=list)
    line_specific_corrections: List[LineCorrection] = Field(default_factory=list)


@AgentRegistry.register
class A1StandardsAuditorAgent(BaseAgent):
    name = "A1_StandardsAuditor"
    version = "1.0.0"
    model = getattr(settings, "TIER1_MODEL", "tier1-standards-model")
    prompt_version = "v1.0"
    output_schema = A1StandardsOutputSchema
    dependencies = []
    routing_rules = {"tier": 1}

    def get_prompt_text(self, context: AgentContext) -> str:
        from app.prompts.loader import get_agent_system_prompt
        system_prompt = get_agent_system_prompt("A1")

        # Format S0 Ground Truth Facts
        s0_facts_summary = []
        if context.s0_static_results:
            for pnum, s0 in context.s0_static_results.items():
                comp = "SUCCESS" if s0.get("compilation_status") or s0.get("compiles", True) else "FAILED"
                comp_err = s0.get("compilation_error") or ""
                ast = s0.get("ast_metrics") or s0.get("ast_complexity") or {}
                cyclomatic = ast.get("cyclomatic_complexity", "N/A")
                nesting = ast.get("max_nesting_depth", "N/A")
                asan = s0.get("sanitizer_checks") or s0.get("sanitizer", "N/A")
                test_vec = s0.get("test_vector_results") or s0.get("test_results", "N/A")
                sim = s0.get("jaccard_similarity", 0.0)

                s0_facts_summary.append(
                    f"Program {pnum} Ground Truth Facts:\n"
                    f"- Compilation Status: {comp}\n"
                    f"- Compilation Error (if any): {comp_err}\n"
                    f"- Cyclomatic Complexity: {cyclomatic}\n"
                    f"- Max Nesting Depth: {nesting}\n"
                    f"- Memory Sanitizer (ASan/UBSan): {asan}\n"
                    f"- Test Vector Execution Results: {test_vec}\n"
                    f"- Code Similarity Metric: {sim}"
                )
        s0_facts_text = "\n\n".join(s0_facts_summary) if s0_facts_summary else "No S0 static analysis facts provided."

        # Format C sources with 1-based line numbers and XML security wrapping
        sources_summary = []
        for pnum, code in context.c_sources.items():
            lines = code.splitlines()
            numbered = [f"{i+1:4d} | {line}" for i, line in enumerate(lines)]
            numbered_code = "\n".join(numbered)
            wrapped_code = PromptSecurityService.wrap_untrusted_content(numbered_code, f"PROGRAM_{pnum}_CODE")
            sources_summary.append(f"=== Program {pnum} Source Code ===\n{wrapped_code}")

        sources_text = "\n\n".join(sources_summary)

        formatted_system_prompt = f"{system_prompt}\n\n{s0_facts_text}\n\nSUBMITTED SOURCE CODE:\n{sources_text}"
        return formatted_system_prompt




    def process(self, context: AgentContext) -> Tuple[str, Dict[str, Any]]:
        self.model = getattr(settings, "A1_MODEL", getattr(settings, "TIER1_MODEL", "qwen3:14b"))
        prompt = self.get_prompt_text(context)
        provider = get_model_provider()

        # First generation attempt
        structured_data = provider.generate(prompt=prompt, model=self.model, schema=self.output_schema)

        # Schema Validation & Retry Handling
        valid, errors = self.validate_output(structured_data)

        if not valid:
            # Retry once with explicit schema warning
            retry_prompt = (
                f"{prompt}\n\n"
                f"CRITICAL SYSTEM NOTICE: Your previous output failed schema validation with errors: {errors}.\n"
                f"You MUST return strictly valid JSON matching the A1StandardsOutputSchema."
            )
            structured_data = provider.generate(prompt=retry_prompt, model=self.model, schema=self.output_schema)
            valid, errors = self.validate_output(structured_data)

            if not valid:
                raise ValueError(f"A1StandardsOutputSchema validation failed after 1 retry: {errors}")


        style_score = structured_data.get("style_score", 0)
        safety_score = structured_data.get("safety_score", 0)
        maint = structured_data.get("maintainability", "UNKNOWN")
        issues_count = len(structured_data.get("standards_issues", []))

        raw_output = (
            f"A1 Standards Audit Completed: Style={style_score}/100, "
            f"Safety={safety_score}/100, Maintainability={maint}, Issues Identified={issues_count}"
        )

        return raw_output, structured_data
