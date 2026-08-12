from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

from app.agents.base import BaseAgent
from app.agents.context import AgentContext
from app.agents.registry import AgentRegistry


class SpecDivergenceItem(BaseModel):
    kind: str = Field(default="cosmetic", description="cosmetic, structural, or capability_gap")
    report_says: str = Field(default="", description="Description from handwritten report")
    report_ref: str = Field(default="", description="Block reference in report transcript")
    code_does: str = Field(default="", description="Observed C code behavior")
    code_ref: List[str] = Field(default_factory=list, description="C source line citations")
    note: str = Field(default="", description="Observation note")


class ErrorConsistencyItem(BaseModel):
    observation: str = Field(default="", description="Factual description of error pattern")
    evidence: List[str] = Field(default_factory=list, description="Evidence citations")
    reading: str = Field(default="", description="Objective reading of inconsistency")


class A4DivergenceItem(BaseModel):
    source: str = Field(default="S0", description="Source of the divergence, such as A2, A3, or S0")
    description: str = Field(default="", description="What diverges and why it matters")
    severity: str = Field(default="LOW", description="LOW, MEDIUM, HIGH, or CRITICAL")
    evidence: List[str] = Field(default_factory=list)


class A4VerificationQuestion(BaseModel):
    question: str = Field(default="")
    expected_answer: str = Field(default="")
    concept: str = Field(default="")
    code_reference: str = Field(default="")


class A4HonestyOutputSchema(BaseModel):
    agent: str = Field(default="A4", description="Agent identifier")
    program_id: Optional[int] = Field(default=None, description="Program ID evaluated")
    alignment_score: int = Field(default=85, ge=0, le=100, description="Code-report alignment score 0-100")
    divergences: List[SpecDivergenceItem] = Field(default_factory=list, description="Divergence items")
    explanation_depth: str = Field(default="adequate", description="Explanation depth: shallow, adequate, deep")
    explanation_evidence: str = Field(default="", description="Evidence for explanation depth rating")
    error_consistency: List[ErrorConsistencyItem] = Field(default_factory=list, description="Error consistency findings")
    peer_similarity_context: Dict[str, Any] = Field(default_factory=dict, description="Cluster similarity context")
    machine_generation_indicators: Dict[str, Any] = Field(
        default_factory=lambda: {
            "present": [],
            "absent": ["uniform_formatting", "syllabus_outside_idioms", "polished_comments"],
            "caveat": "No indicator is proof; all can occur in honest work."
        }
    )
    review_priority: str = Field(default="low", description="Teacher review priority: none, low, medium, high")
    review_reason: str = Field(default="Normal alignment observed.", description="Reason for assigned review priority")
    confidence: Any = Field(default=0.95, description="Confidence rating (0.0-1.0 or high/medium/low)")

    # Legacy fields for backward compatibility
    implementation_mode: str = Field(default="REAL IMPLEMENTATION", description="SIMULATION or REAL IMPLEMENTATION")
    backend_name: str = Field(default="A4_HonestyAuditor", description="Backend used for consistency analysis")
    alignment: str = Field(default="ALIGNED", description="Overall alignment label: ALIGNED, PARTIALLY_ALIGNED, or DIVERGENT")
    divergence: List[A4DivergenceItem] = Field(default_factory=list)
    verification_questions: List[A4VerificationQuestion] = Field(default_factory=list)
    teacher_only: bool = Field(default=True)
    s0_similarity: Dict[str, Any] = Field(default_factory=dict)
    notes: List[str] = Field(default_factory=list)


@AgentRegistry.register
class A4HonestyAuditorAgent(BaseAgent):
    name = "A4_HonestyAuditor"
    version = "1.0.0"
    model = "simulation-consistency-model"
    prompt_version = "v1.0"
    output_schema = A4HonestyOutputSchema
    dependencies = ["A1_StandardsAuditor", "A2_LogicAuditor", "A3_ReportAuditor"]
    routing_rules = {"tier": 2, "teacher_only": True}

    def get_prompt_text(self, context: AgentContext) -> str:
        from app.prompts.loader import get_agent_system_prompt
        system_prompt = get_agent_system_prompt("A4")
        return f"{system_prompt}\n\n[CONFIDENTIAL TEACHER-ONLY EVALUATION CONTEXT]"


    def _extract_similarity(self, context: AgentContext) -> Dict[str, Any]:
        similarity_data: Dict[str, Any] = {}
        for program_number, s0_result in context.s0_static_results.items():
            similarity = s0_result.get("similarity", {}) if isinstance(s0_result, dict) else {}
            similarity_data[str(program_number)] = {
                "jaccard_baseline": similarity.get("jaccard_baseline", 0.0),
                "similarity_band": similarity.get("similarity_band", "NORMAL"),
            }
        return similarity_data

    def _load_previous(self, context: AgentContext, agent_name: str) -> Dict[str, Any]:
        payload = context.previous_agent_outputs.get(agent_name, {}) if context.previous_agent_outputs else {}
        return payload if isinstance(payload, dict) else {}

    def process(self, context: AgentContext) -> Tuple[str, Dict[str, Any]]:
        a1_output = self._load_previous(context, "A1_StandardsAuditor")
        a2_output = self._load_previous(context, "A2_LogicAuditor")
        a3_output = self._load_previous(context, "A3_ReportAuditor")
        similarity_data = self._extract_similarity(context)

        divergences: List[A4DivergenceItem] = []
        verification_questions: List[A4VerificationQuestion] = []
        notes: List[str] = ["SIMULATION backend active; teacher review data can be replaced later with a model-backed consistency check."]

        if a2_output.get("algorithm_correctness") in {"INCORRECT", "PARTIALLY_CORRECT"}:
            divergences.append(
                A4DivergenceItem(
                    source="A2",
                    description="A2 indicates that the implementation or edge-case handling may not fully match the claimed method.",
                    severity="HIGH" if a2_output.get("algorithm_correctness") == "INCORRECT" else "MEDIUM",
                    evidence=[f"algorithm_correctness={a2_output.get('algorithm_correctness')}"],
                )
            )

        if a3_output.get("human_review_required") or a3_output.get("confidence", 1.0) < 0.75:
            divergences.append(
                A4DivergenceItem(
                    source="A3",
                    description="A3 confidence is below the review gate or requires human review, so the report evidence is not fully settled.",
                    severity="MEDIUM",
                    evidence=[f"confidence={a3_output.get('confidence', 0.0)}"],
                )
            )

        if any((sim.get("similarity_band") or "NORMAL") != "NORMAL" for sim in similarity_data.values()):
            divergences.append(
                A4DivergenceItem(
                    source="S0",
                    description="At least one program shows elevated similarity and needs teacher review for possible overlap or imitation.",
                    severity="HIGH",
                    evidence=[f"program={program}, band={sim.get('similarity_band')}, score={sim.get('jaccard_baseline')}" for program, sim in similarity_data.items() if (sim.get('similarity_band') or "NORMAL") != "NORMAL"],
                )
            )

        a1_score = int(a1_output.get("style_score", 0) or 0)
        a2_score = int(a2_output.get("logic_score", 0) or 0)
        a3_score = int(a3_output.get("ocr_score", 0) or 0)
        average_signal = (a1_score + a2_score + a3_score) / 3 if (a1_score or a2_score or a3_score) else 0.0

        if average_signal >= 80 and not divergences:
            alignment = "ALIGNED"
            review_priority = "LOW"
        elif average_signal >= 60:
            alignment = "PARTIALLY_ALIGNED"
            review_priority = "MEDIUM"
        else:
            alignment = "DIVERGENT"
            review_priority = "HIGH"

        if divergences:
            review_priority = "HIGH" if any(item.severity in {"HIGH", "CRITICAL"} for item in divergences) else review_priority

        if not divergences:
            verification_questions.extend(
                [
                    A4VerificationQuestion(
                        question="Explain why the report page mapping matches Program 1.",
                        expected_answer="The explanation should reference the matching logic and the observed page content.",
                        concept="report-to-code mapping",
                        code_reference="submission.report_pages[0]",
                    ),
                    A4VerificationQuestion(
                        question="Which part of the code most strongly supports the claimed algorithm?",
                        expected_answer="The student should point to the key loop, decision branch, or helper function used in the program.",
                        concept="algorithm evidence",
                        code_reference="submission.programs",
                    ),
                ]
            )
        else:
            verification_questions.extend(
                [
                    A4VerificationQuestion(
                        question="Show the exact code lines that support the report description.",
                        expected_answer="The student should identify precise code lines or functions and explain the linkage.",
                        concept="evidence alignment",
                        code_reference="submission.programs",
                    ),
                    A4VerificationQuestion(
                        question="Why does the S0 similarity result not indicate copied or template-based code?",
                        expected_answer="The student should explain genuine differences in structure, identifiers, or logic.",
                        concept="similarity review",
                        code_reference="s0_static_results",
                    ),
                    A4VerificationQuestion(
                        question="What part of the report still needs teacher review and why?",
                        expected_answer="The student should acknowledge the unresolved ambiguity and explain it honestly.",
                        concept="consistency review",
                        code_reference="a3_output",
                    ),
                ]
            )

        confidence = 0.88 if not divergences else 0.72 if len(divergences) == 1 else 0.58

        structured = {
            "implementation_mode": "SIMULATION",
            "backend_name": "SimulationA4HonestyBackend",
            "alignment": alignment,
            "divergence": [item.model_dump() for item in divergences],
            "review_priority": review_priority,
            "verification_questions": [item.model_dump() for item in verification_questions[:6]],
            "teacher_only": True,
            "confidence": confidence,
            "s0_similarity": similarity_data,
            "notes": notes,
        }

        raw_output = f"A4 Honesty Audit [{alignment}] priority={review_priority} divergences={len(divergences)}"
        return raw_output, structured
