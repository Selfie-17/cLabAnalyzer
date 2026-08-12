from __future__ import annotations

from typing import Any, Dict, List, Tuple

from pydantic import BaseModel, Field

from app.agents.base import BaseAgent
from app.agents.context import AgentContext
from app.agents.registry import AgentRegistry


from typing import Optional


class A6NoveltySignal(BaseModel):
    signal: str = Field(default="")
    value: Any = Field(default="")
    explanation: str = Field(default="")


class A6NoveltyOutputSchema(BaseModel):
    agent: str = Field(default="A6", description="Agent identifier")
    program_id: Optional[int] = Field(default=None, description="Program ID evaluated")
    rating: str = Field(default="baseline", description="Rating: below_baseline, baseline, baseline_plus, novel_application, novel_design")
    provisional: bool = Field(default=False, description="True if above baseline and awaiting human confirmation")
    evidence: List[Dict[str, Any]] = Field(default_factory=list, description="Evidence observations with line citations")
    tests: Dict[str, str] = Field(
        default_factory=lambda: {
            "T1_substance": "pass",
            "T2_ownership": "pass",
            "T3_correctness": "pass",
            "T4_cluster": "pass",
            "T5_explicable": "pass"
        },
        description="Results of tests T1-T5"
    )
    pseudo_novelty_found: List[str] = Field(default_factory=list, description="Superficial changes flagged as pseudo-novelty")
    ownership_doubt: Optional[str] = Field(default=None, description="Doubt regarding code ownership")
    verification_question: Optional[str] = Field(default=None, description="Verification question for examiner")
    confidence: Any = Field(default=0.95, description="Confidence rating (0.0-1.0 or high/medium/low)")

    # Legacy fields for backward compatibility
    implementation_mode: str = Field(default="REAL IMPLEMENTATION", description="SIMULATION or REAL IMPLEMENTATION")
    backend_name: str = Field(default="A6_NoveltyAssessor", description="Backend used for novelty assessment")
    novelty_classification: str = Field(default="baseline", description="below_baseline, baseline, baseline_plus, or novel")
    teacher_confirmation_required: bool = Field(default=False, description="Whether teacher confirmation is required")
    novelty_candidate: bool = Field(default=False, description="Whether the result should escalate for review")
    baseline_summary: Dict[str, Any] = Field(default_factory=dict)
    observed_summary: Dict[str, Any] = Field(default_factory=dict)
    signals: List[A6NoveltySignal] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)


@AgentRegistry.register
class A6NoveltyAssessorAgent(BaseAgent):
    name = "A6_NoveltyAssessor"
    version = "1.0.0"
    model = "simulation-novelty-model"
    prompt_version = "v1.0"
    output_schema = A6NoveltyOutputSchema
    dependencies = ["A1_StandardsAuditor", "A2_LogicAuditor", "A4_HonestyAuditor"]
    routing_rules = {"tier": 2, "teacher_only": True}

    def get_prompt_text(self, context: AgentContext) -> str:
        from app.prompts.loader import get_agent_system_prompt
        return get_agent_system_prompt("A6")


    def _load_previous(self, context: AgentContext, agent_name: str) -> Dict[str, Any]:
        payload = context.previous_agent_outputs.get(agent_name, {}) if context.previous_agent_outputs else {}
        return payload if isinstance(payload, dict) else {}

    def _collect_baseline(self, context: AgentContext) -> Dict[str, Any]:
        payload = context.problem_pack_payload or {}
        programs = payload.get("programs", []) if isinstance(payload, dict) else []
        novelty_baselines = [p.get("novelty_baseline", {}) for p in programs if isinstance(p, dict)]
        first = novelty_baselines[0] if novelty_baselines else {}
        if not isinstance(first, dict):
            first = {}
        return {
            "ast_depth_mean": first.get("ast_depth_mean", 0.0),
            "cyclomatic_complexity": first.get("cyclomatic_complexity", 0),
            "program_count": len(programs),
        }

    def _observed_summary(self, context: AgentContext) -> Dict[str, Any]:
        a1 = self._load_previous(context, "A1_StandardsAuditor")
        a2 = self._load_previous(context, "A2_LogicAuditor")
        a4 = self._load_previous(context, "A4_HonestyAuditor")

        ast_depths: List[float] = []
        cyclomatic_scores: List[float] = []
        for s0_result in context.s0_static_results.values():
            ast_metrics = (s0_result or {}).get("ast_metrics", {}) if isinstance(s0_result, dict) else {}
            if isinstance(ast_metrics, dict):
                ast_depths.append(float(ast_metrics.get("max_nesting_depth", 0) or 0))
                cyclomatic_scores.append(float(ast_metrics.get("cyclomatic_complexity", 0) or 0))

        return {
            "style_score": int(a1.get("style_score", 0) or 0),
            "logic_score": int(a2.get("logic_score", 0) or 0),
            "a4_review_priority": str(a4.get("review_priority", "LOW")),
            "mean_ast_depth": round(sum(ast_depths) / len(ast_depths), 2) if ast_depths else 0.0,
            "mean_cyclomatic_complexity": round(sum(cyclomatic_scores) / len(cyclomatic_scores), 2) if cyclomatic_scores else 0.0,
            "program_count": len(context.c_sources or {}),
        }

    def process(self, context: AgentContext) -> Tuple[str, Dict[str, Any]]:
        baseline = self._collect_baseline(context)
        observed = self._observed_summary(context)

        signals: List[A6NoveltySignal] = []
        notes: List[str] = ["SIMULATION backend active; production novelty scoring can later be replaced with a model-backed assessor."]

        ast_delta = observed["mean_ast_depth"] - float(baseline.get("ast_depth_mean", 0.0) or 0.0)
        cyclomatic_delta = observed["mean_cyclomatic_complexity"] - float(baseline.get("cyclomatic_complexity", 0) or 0.0)
        logic_score = observed["logic_score"]
        style_score = observed["style_score"]

        signals.append(A6NoveltySignal(signal="ast_depth_delta", value=round(ast_delta, 2), explanation="Observed AST nesting compared with the novelty baseline."))
        signals.append(A6NoveltySignal(signal="cyclomatic_delta", value=round(cyclomatic_delta, 2), explanation="Observed cyclomatic complexity compared with the novelty baseline."))
        signals.append(A6NoveltySignal(signal="logic_score", value=logic_score, explanation="Logic quality signal from A2."))
        signals.append(A6NoveltySignal(signal="style_score", value=style_score, explanation="Style signal from A1."))

        novelty_index = 0.0
        if ast_delta >= 1.5:
            novelty_index += 0.35
        elif ast_delta >= 0.5:
            novelty_index += 0.15

        if cyclomatic_delta >= 2:
            novelty_index += 0.3
        elif cyclomatic_delta >= 1:
            novelty_index += 0.12

        if logic_score >= 90 and style_score >= 90:
            novelty_index += 0.18

        if observed["a4_review_priority"] == "HIGH":
            novelty_index += 0.15
            notes.append("A4 review priority elevated the novelty signal.")

        if observed["logic_score"] < 65:
            novelty_index -= 0.1

        novelty_index = max(0.0, min(1.0, novelty_index))

        if novelty_index < 0.2:
            novelty_classification = "below_baseline"
        elif novelty_index < 0.45:
            novelty_classification = "baseline"
        elif novelty_index < 0.7:
            novelty_classification = "baseline_plus"
        else:
            novelty_classification = "novel"

        teacher_confirmation_required = novelty_classification in {"baseline_plus", "novel"}
        novelty_candidate = teacher_confirmation_required or novelty_classification == "novel"
        confidence = 0.92 if novelty_classification in {"below_baseline", "baseline"} else 0.76 if novelty_classification == "baseline_plus" else 0.64

        if teacher_confirmation_required:
            notes.append("Teacher confirmation required before any grading impact is applied.")

        structured = {
            "implementation_mode": "SIMULATION",
            "backend_name": "SimulationA6NoveltyBackend",
            "novelty_classification": novelty_classification,
            "teacher_confirmation_required": teacher_confirmation_required,
            "novelty_candidate": novelty_candidate,
            "confidence": confidence,
            "baseline_summary": baseline,
            "observed_summary": observed,
            "signals": [signal.model_dump() for signal in signals],
            "notes": notes,
        }

        raw_output = f"A6 Novelty Assessor [{novelty_classification}] teacher_confirmation_required={teacher_confirmation_required}"
        return raw_output, structured
