from __future__ import annotations

from typing import Any, Dict, List, Tuple

from pydantic import BaseModel, Field

from app.agents.base import BaseAgent
from app.agents.context import AgentContext
from app.agents.registry import AgentRegistry


class A7CapabilityOutputSchema(BaseModel):
    implementation_mode: str = Field(description="SIMULATION or REAL IMPLEMENTATION")
    backend_name: str = Field(description="Backend used for capability classification")
    capability_band: str = Field(description="Basic, Intermediate, or Pro")
    human_confirmation_required: bool = Field(description="True if Pro band requires human confirmation")
    confidence: float = Field(ge=0.0, le=1.0)
    concept_gaps: List[str] = Field(default_factory=list)
    trajectory: str = Field(description="Improving, Stable, or Needs Reinforcement")
    strongest_program: Dict[str, Any] = Field(default_factory=dict)
    weakest_program: Dict[str, Any] = Field(default_factory=dict)
    next_band_requirements: List[str] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)


@AgentRegistry.register
class A7CapabilityClassifierAgent(BaseAgent):
    name = "A7_CapabilityClassifier"
    version = "1.0.0"
    model = "simulation-capability-model"
    prompt_version = "v1.0"
    output_schema = A7CapabilityOutputSchema
    dependencies = ["A1_StandardsAuditor", "A2_LogicAuditor", "A4_HonestyAuditor", "A6_NoveltyAssessor"]
    routing_rules = {"tier": 2, "teacher_only": False}

    def get_prompt_text(self, context: AgentContext) -> str:
        from app.prompts.loader import get_agent_system_prompt
        return get_agent_system_prompt("A7")


    def _load_previous(self, context: AgentContext, agent_name: str) -> Dict[str, Any]:
        payload = context.previous_agent_outputs.get(agent_name, {}) if context.previous_agent_outputs else {}
        return payload if isinstance(payload, dict) else {}

    def process(self, context: AgentContext) -> Tuple[str, Dict[str, Any]]:
        a1 = self._load_previous(context, "A1_StandardsAuditor")
        a2 = self._load_previous(context, "A2_LogicAuditor")
        a4 = self._load_previous(context, "A4_HonestyAuditor")
        a6 = self._load_previous(context, "A6_NoveltyAssessor")

        style_score = int(a1.get("style_score", 70) or 70)
        logic_score = int(a2.get("logic_score", 70) or 70)
        review_priority = str(a4.get("review_priority", "LOW"))
        novelty_classification = str(a6.get("novelty_classification", "baseline"))

        # Program performance analysis
        program_scores: Dict[str, float] = {}
        c_sources = context.c_sources or {}
        for prog_id, s0_res in (context.s0_static_results or {}).items():
            prog_key = str(prog_id)
            compilation = (s0_res or {}).get("compilation", {}) if isinstance(s0_res, dict) else {}
            passed_tests = len((s0_res or {}).get("tests", []) or []) if isinstance(s0_res, dict) else 0
            compiled = bool(compilation.get("success", False)) if isinstance(compilation, dict) else False
            score = (100.0 if compiled else 0.0) + (passed_tests * 10.0)
            program_scores[prog_key] = score

        if not program_scores and c_sources:
            for prog_key in c_sources:
                program_scores[str(prog_key)] = 50.0

        if program_scores:
            sorted_progs = sorted(program_scores.items(), key=lambda x: x[1], reverse=True)
            strongest_prog_id = sorted_progs[0][0]
            weakest_prog_id = sorted_progs[-1][0]
            strongest_program = {"program_id": strongest_prog_id, "score": sorted_progs[0][1]}
            weakest_program = {"program_id": weakest_prog_id, "score": sorted_progs[-1][1]}
        else:
            strongest_program = {"program_id": "N/A", "score": 0.0}
            weakest_program = {"program_id": "N/A", "score": 0.0}

        # Capability classification logic
        composite_score = (style_score + logic_score) / 2.0
        if composite_score >= 85 and novelty_classification in ["baseline_plus", "novel"] and review_priority != "HIGH":
            capability_band = "Pro"
        elif composite_score >= 60:
            capability_band = "Intermediate"
        else:
            capability_band = "Basic"

        human_confirmation = (capability_band == "Pro") or (novelty_classification == "novel") or (review_priority == "HIGH")

        # Concept gaps
        concept_gaps: List[str] = []
        if logic_score < 70:
            concept_gaps.append("Algorithmic correctness and edge case handling")
        if style_score < 70:
            concept_gaps.append("Coding standards and style guidelines")
        if review_priority == "HIGH":
            concept_gaps.append("Consistency between written report and code logic")
        if not concept_gaps:
            concept_gaps.append("None identified; maintaining high proficiency")

        # Trajectory
        if composite_score >= 80:
            trajectory = "Improving"
        elif composite_score >= 60:
            trajectory = "Stable"
        else:
            trajectory = "Needs Reinforcement"

        # Next band requirements
        if capability_band == "Basic":
            next_band_reqs = [
                "Achieve logic score >= 60 across all programs",
                "Ensure clean GCC compilation without warnings",
                "Follow standard C naming conventions and formatting"
            ]
        elif capability_band == "Intermediate":
            next_band_reqs = [
                "Achieve logic score >= 85 and style score >= 85",
                "Demonstrate baseline-plus or novel algorithmic solutions",
                "Maintain high consistency across report and program implementations"
            ]
        else:  # Pro
            next_band_reqs = [
                "Obtain teacher confirmation for Pro capability band",
                "Maintain top-tier performance across advanced problem packs"
            ]

        notes = [
            "SIMULATION backend active; capability classification computed from aggregated A1/A2/A4/A6 metrics.",
            f"Composite score: {composite_score:.1f} (Style: {style_score}, Logic: {logic_score})."
        ]

        if capability_band == "Pro":
            notes.append("Pro capability band assigned; requires human teacher confirmation.")

        output_data = A7CapabilityOutputSchema(
            implementation_mode="SIMULATION",
            backend_name="SimulationCapabilityClassifierBackend",
            capability_band=capability_band,
            human_confirmation_required=human_confirmation,
            confidence=0.88,
            concept_gaps=concept_gaps,
            trajectory=trajectory,
            strongest_program=strongest_program,
            weakest_program=weakest_program,
            next_band_requirements=next_band_reqs,
            notes=notes,
        ).model_dump()

        raw_response = (
            f"Capability Band: {capability_band}\n"
            f"Human Confirmation Required: {human_confirmation}\n"
            f"Trajectory: {trajectory}\n"
            f"Strongest Program: {strongest_program}\n"
            f"Weakest Program: {weakest_program}"
        )

        return raw_response, output_data
