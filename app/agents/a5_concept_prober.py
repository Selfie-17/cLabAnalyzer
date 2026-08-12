from __future__ import annotations

from typing import Any, Dict, List, Tuple

from pydantic import BaseModel, Field

from app.agents.base import BaseAgent
from app.agents.context import AgentContext
from app.agents.registry import AgentRegistry


class A5ConceptQuestion(BaseModel):
    question: str
    expected_answer: str
    concept: str
    code_reference: str


class A5ConceptOutputSchema(BaseModel):
    implementation_mode: str = Field(description="SIMULATION or REAL IMPLEMENTATION")
    backend_name: str = Field(description="Backend used for concept probing")
    question_count: int = Field(ge=0, le=6)
    confidence: float = Field(ge=0.0, le=1.0)
    questions: List[A5ConceptQuestion] = Field(default_factory=list)
    personalization_summary: List[str] = Field(default_factory=list)
    teacher_only: bool = Field(default=True)
    notes: List[str] = Field(default_factory=list)


@AgentRegistry.register
class A5ConceptProberAgent(BaseAgent):
    name = "A5_ConceptProber"
    version = "1.0.0"
    model = "simulation-question-model"
    prompt_version = "v1.0"
    output_schema = A5ConceptOutputSchema
    dependencies = ["A1_StandardsAuditor", "A2_LogicAuditor", "A4_HonestyAuditor"]
    routing_rules = {"tier": 2, "teacher_only": True}

    def get_prompt_text(self, context: AgentContext) -> str:
        from app.prompts.loader import get_agent_system_prompt
        return get_agent_system_prompt("A5")


    def _load_previous(self, context: AgentContext, agent_name: str) -> Dict[str, Any]:
        payload = context.previous_agent_outputs.get(agent_name, {}) if context.previous_agent_outputs else {}
        return payload if isinstance(payload, dict) else {}

    def _program_reference(self, program_number: int | None) -> str:
        return f"Program {program_number}" if program_number is not None else "submission.programs"

    def _append_question(self, questions: List[A5ConceptQuestion], question: str, expected_answer: str, concept: str, code_reference: str) -> None:
        if len(questions) < 6:
            questions.append(
                A5ConceptQuestion(
                    question=question,
                    expected_answer=expected_answer,
                    concept=concept,
                    code_reference=code_reference,
                )
            )

    def process(self, context: AgentContext) -> Tuple[str, Dict[str, Any]]:
        a1_output = self._load_previous(context, "A1_StandardsAuditor")
        a2_output = self._load_previous(context, "A2_LogicAuditor")
        a4_output = self._load_previous(context, "A4_HonestyAuditor")

        questions: List[A5ConceptQuestion] = []
        summary: List[str] = []

        for program_number, source_code in sorted((context.c_sources or {}).items()):
            code_reference = self._program_reference(program_number)
            if "printf" in source_code.lower():
                self._append_question(
                    questions,
                    f"Explain the exact output produced by {code_reference} and why.",
                    "The student should name the output and connect it to the printf path or equivalent output statements.",
                    "program output tracing",
                    code_reference,
                )
            if "while" in source_code.lower() or "for" in source_code.lower():
                self._append_question(
                    questions,
                    f"Why does the loop in {code_reference} terminate, and what would make it fail?",
                    "The student should explain the loop invariant or termination condition and identify a failure case.",
                    "loop termination",
                    code_reference,
                )
            if "if" in source_code.lower():
                self._append_question(
                    questions,
                    f"What edge case does the branching in {code_reference} protect against?",
                    "The student should identify a branch-dependent edge case and explain the resulting behavior.",
                    "conditional reasoning",
                    code_reference,
                )
            if len(questions) >= 6:
                break

        if a2_output.get("logical_flaws"):
            flaw = a2_output["logical_flaws"][0]
            self._append_question(
                questions,
                "Walk through the first logic flaw identified by A2 and show how you would correct it.",
                "The student should state the flaw, the affected logic, and a correction grounded in the code.",
                "logic correction",
                flaw.get("location", "A2 logical_flaws[0]"),
            )
            summary.append("A2 logic flaws were used to target a corrective question.")
        elif a2_output.get("algorithm_correctness") in {"PARTIALLY_CORRECT", "INCORRECT"}:
            self._append_question(
                questions,
                "Why is the algorithm only partially correct or incorrect according to A2?",
                "The student should identify the missing precondition, logic gap, or boundary failure.",
                "algorithm correctness",
                "A2 algorithm_correctness",
            )
            summary.append("A2 correctness status was used to personalize an algorithm question.")

        if a1_output.get("style_score", 100) < 80:
            self._append_question(
                questions,
                "Which coding style issue would you fix first in the program, and why?",
                "The student should explain the highest-priority style problem and its improvement.",
                "style remediation",
                "A1 style_score",
            )
            summary.append("A1 style score informed a remediation question.")

        if a4_output.get("divergence"):
            self._append_question(
                questions,
                "What evidence best resolves the strongest honesty or consistency divergence?",
                "The student should point to the exact code or report detail that resolves the inconsistency.",
                "honesty and consistency",
                "A4 divergence",
            )
            summary.append("A4 divergence data informed a consistency question.")

        if any((sim.get("similarity_band") or "NORMAL") != "NORMAL" for sim in (a4_output.get("s0_similarity") or {}).values()):
            self._append_question(
                questions,
                "Why does the similarity result still reflect genuine student work instead of templated copying?",
                "The student should distinguish legitimate similarity from copied structure or identifiers.",
                "similarity reasoning",
                "S0 similarity",
            )
            summary.append("S0 similarity data informed a similarity question.")

        if not questions:
            self._append_question(
                questions,
                "Summarize the core idea implemented in your strongest program.",
                "The student should explain the algorithm, the control flow, and the output at a high level.",
                "core program understanding",
                self._program_reference(next(iter((context.c_sources or {}).keys()), None)),
            )
            summary.append("Fallback concept question generated because no stronger signal was available.")

        structured = {
            "implementation_mode": "SIMULATION",
            "backend_name": "SimulationA5ConceptBackend",
            "question_count": len(questions),
            "confidence": 0.9 if len(questions) >= 4 else 0.78,
            "questions": [question.model_dump() for question in questions],
            "personalization_summary": summary,
            "teacher_only": True,
            "notes": ["SIMULATION backend active; replace with model-backed concept probing later."],
        }

        raw_output = f"A5 Concept Prober generated {len(questions)} questions"
        return raw_output, structured
