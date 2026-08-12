from typing import List, Dict, Any, Tuple
from pydantic import BaseModel, Field

from app.config.settings import settings
from app.agents.base import BaseAgent

from app.agents.context import AgentContext
from app.agents.registry import AgentRegistry
from app.providers.factory import get_model_provider


from typing import Optional


class CorrectnessItem(BaseModel):
    test: str = Field(default="in_1", description="Test vector name")
    status: str = Field(default="passed", description="Status: passed or failed")
    fragile_pass: bool = Field(default=False, description="Passes accidentally")
    root_cause: str = Field(default="", description="Root cause explanation")
    lines: List[str] = Field(default_factory=list, description="C source line citations")


class PitfallMatchItem(BaseModel):
    pitfall_id: str = Field(default="", description="ID from pitfall taxonomy")
    lines: List[str] = Field(default_factory=list, description="Line citations")
    state: str = Field(default="causing_failure", description="State: causing_failure or latent")
    note: str = Field(default="", description="Observation note")


class ConceptEvidenceItem(BaseModel):
    concept: str = Field(default="", description="Concept tag from CONCEPT_VOCAB")
    level: str = Field(default="functional", description="Level: absent, imitated, functional, fluent")
    lines: List[str] = Field(default_factory=list, description="Line citations")
    note: str = Field(default="", description="Observation note")


class EdgeCaseItem(BaseModel):
    case_description: str = Field(default="", description="Edge case scenario description")
    handled: bool = Field(default=True, description="Whether the C code correctly handles this edge case")
    impact: str = Field(default="LOW", description="Potential impact if unhandled (LOW, MEDIUM, HIGH)")


class LogicalFlawItem(BaseModel):
    description: str = Field(default="", description="Explanation of logical flaw")
    severity: str = Field(default="LOW", description="Flaw severity (LOW, MEDIUM, HIGH, CRITICAL)")
    location: str = Field(default="", description="Line number or function location")


class ComplexityAnalysisItem(BaseModel):
    time_complexity: str = Field(default="O(N)", description="Estimated time complexity (e.g. O(N log N))")
    space_complexity: str = Field(default="O(1)", description="Estimated space complexity (e.g. O(1))")
    optimal_time_complexity: str = Field(default="O(N)", description="Optimal expected time complexity")
    optimal_space_complexity: str = Field(default="O(1)", description="Optimal expected space complexity")


class A2LogicOutputSchema(BaseModel):
    agent: str = Field(default="A2", description="Agent identifier")
    program_id: Optional[int] = Field(default=None, description="Program ID evaluated")
    approach_summary: str = Field(default="Standard algorithmic approach.", description="Summary of algorithm control flow")
    correctness_analysis: List[CorrectnessItem] = Field(default_factory=list, description="Analysis of test vector passes/failures")
    pitfall_matches: List[PitfallMatchItem] = Field(default_factory=list, description="Matched pitfalls from taxonomy")
    undefined_behaviour: List[Dict[str, Any]] = Field(default_factory=list, description="Detected undefined behavior")
    concept_evidence: List[ConceptEvidenceItem] = Field(default_factory=list, description="Demonstrated concept levels")
    logic_quality: int = Field(default=3, ge=0, le=4, description="Logic quality score 0-4")
    generalisation_observed: Optional[str] = Field(default=None, description="Observed generalisations")
    efficiency_note: Optional[str] = Field(default=None, description="Algorithmic efficiency note")
    confidence: str = Field(default="high", description="Confidence level")
    disputes: List[str] = Field(default_factory=list, description="Disputes if any")

    # Legacy fields for backward compatibility
    logic_score: int = Field(default=75, ge=0, le=100, description="Algorithmic logic score (0-100)")
    algorithm_correctness: str = Field(default="CORRECT", description="Correctness: CORRECT, PARTIALLY_CORRECT, INCORRECT")
    edge_case_handling: List[EdgeCaseItem] = Field(default_factory=list)
    logical_flaws: List[LogicalFlawItem] = Field(default_factory=list)
    complexity_analysis: ComplexityAnalysisItem = Field(
        default_factory=lambda: ComplexityAnalysisItem(
            time_complexity="O(N)",
            space_complexity="O(1)",
            optimal_time_complexity="O(N)",
            optimal_space_complexity="O(1)"
        )
    )


@AgentRegistry.register
class A2LogicAuditorAgent(BaseAgent):
    name = "A2_LogicAuditor"
    version = "1.0.0"
    model = "tier1-logic-model"
    prompt_version = "v1.0"
    output_schema = A2LogicOutputSchema
    dependencies = []
    routing_rules = {"tier": 1}

    def get_prompt_text(self, context: AgentContext) -> str:
        from app.prompts.loader import get_agent_system_prompt
        system_prompt = get_agent_system_prompt("A2")
        sources_summary = []
        for pnum, code in context.c_sources.items():
            sources_summary.append(f"--- Program {pnum} ---\n{code}\n")
        sources_text = "\n".join(sources_summary)

        s0_summary = []
        if context.s0_static_results:
            for pnum, s0_data in context.s0_static_results.items():
                s0_summary.append(f"Program {pnum} S0 Static Analysis Findings: {s0_data}")
        s0_text = ("\nS0 GROUND TRUTH FACTS:\n" + "\n".join(s0_summary)) if s0_summary else ""

        return f"{system_prompt}\n\nSTUDENT SOURCE CODE:\n{sources_text}{s0_text}"



    def process(self, context: AgentContext) -> Tuple[str, Dict[str, Any]]:
        self.model = getattr(settings, "A2_MODEL", getattr(settings, "TIER2_MODEL", "qwen3-coder:30b"))
        prompt = self.get_prompt_text(context)
        provider = get_model_provider()

        # First generation attempt
        structured_data = provider.generate(prompt=prompt, model=self.model, schema=self.output_schema)

        # Schema Validation & Retry Handling
        valid, errors = self.validate_output(structured_data)

        if not valid:
            retry_prompt = (
                f"{prompt}\n\n"
                f"CRITICAL SYSTEM NOTICE: Your previous output failed schema validation with errors: {errors}.\n"
                f"You MUST return strictly valid JSON matching A2LogicOutputSchema."
            )
            structured_data = provider.generate(prompt=retry_prompt, model=self.model, schema=self.output_schema)
            valid, errors = self.validate_output(structured_data)

            if not valid:
                raise ValueError(f"A2LogicOutputSchema validation failed after 1 retry: {errors}")

        raw_output = f"A2 Logic Audit: Score={structured_data.get('logic_score')}, Correctness={structured_data.get('algorithm_correctness')}"
        return raw_output, structured_data

