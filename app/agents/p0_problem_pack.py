from typing import List, Dict, Any, Tuple, Optional
from pydantic import BaseModel, Field

from app.config.settings import settings
from app.agents.base import BaseAgent
from app.agents.context import AgentContext
from app.agents.registry import AgentRegistry
from app.providers.factory import get_model_provider


class CanonicalSolutionItem(BaseModel):
    level: str = Field(description="Sophistication level: basic, intermediate, pro")
    code: str = Field(description="C11 source code implementation")
    explanation: str = Field(description="Technical rationale for implementation level")


class ConceptMapItem(BaseModel):
    concept: str = Field(description="C concept name from controlled vocabulary")
    tag: str = Field(description="PRIMARY or INCIDENTAL")


class PitfallItem(BaseModel):
    id: str = Field(description="Pitfall ID e.g. PIT-01")
    short_name: str = Field(description="Short descriptive name")
    description: str = Field(description="Detailed mistake description")
    how_it_appears: str = Field(description="Code manifestation")
    misconception: str = Field(description="Student misconception behind error")
    severity: str = Field(description="blocker, major, or minor")
    diagnostic_question: str = Field(description="Question exposing the pitfall")


class VivaQuestion(BaseModel):
    stage: int = Field(description="Stage 1, 2, or 3")
    question: str = Field(description="Question text")
    model_answer: str = Field(description="Model answer")
    follow_up: str = Field(description="Follow-up question if correct")
    rescue_prompt: str = Field(description="Rescue prompt if stuck")


class NoveltyBaselineSchema(BaseModel):
    expected_shape: str = Field(description="Structure ~80% students write")
    above_baseline: List[str] = Field(default_factory=list, description="Above baseline features")
    pseudo_novelty: List[str] = Field(default_factory=list, description="Superficial changes")


class TestVectorItem(BaseModel):
    input: str = Field(description="Standard input string")
    expected_output: str = Field(description="Expected standard output string")
    weight: float = Field(default=1.0, description="Test weight")


class P0ProblemPackOutputSchema(BaseModel):
    title: str = Field(description="Problem pack title")
    description: str = Field(description="Problem description and learning objectives")
    canonical_solutions: List[CanonicalSolutionItem] = Field(default_factory=list)
    concept_map: List[ConceptMapItem] = Field(default_factory=list)
    pitfall_taxonomy: List[PitfallItem] = Field(default_factory=list)
    fundamental_probes: List[str] = Field(default_factory=list)
    viva_bank: List[VivaQuestion] = Field(default_factory=list)
    novelty_baseline: Optional[NoveltyBaselineSchema] = None
    test_vectors: List[TestVectorItem] = Field(default_factory=list)


@AgentRegistry.register
class P0ProblemPackAgent(BaseAgent):
    name = "P0_ProblemPack"
    version = "1.0.0"
    model = getattr(settings, "P0_MODEL", "gemini-3.6-flash")
    prompt_version = "v1.0"
    output_schema = P0ProblemPackOutputSchema
    dependencies = []
    routing_rules = {"tier": 1}

    def get_prompt_text(self, context: AgentContext) -> str:
        from app.prompts.loader import get_agent_system_prompt
        system_prompt = get_agent_system_prompt("P0")
        
        problem_info = f"Problem Title/Statement: {context.c_sources.get(1, 'Standard C Lab Problem')}"
        return f"{system_prompt}\n\nINPUT PROBLEM:\n{problem_info}"

    def process(self, context: AgentContext) -> Tuple[str, Dict[str, Any]]:
        self.model = getattr(settings, "P0_MODEL", getattr(settings, "GEMINI_MODEL", "gemini-3.6-flash"))
        prompt = self.get_prompt_text(context)
        provider = get_model_provider()

        structured_data = provider.generate(prompt=prompt, model=self.model, schema=self.output_schema)
        valid, errors = self.validate_output(structured_data)

        if not valid:
            retry_prompt = (
                f"{prompt}\n\n"
                f"CRITICAL SYSTEM NOTICE: Your previous output failed schema validation: {errors}.\n"
                f"You MUST return strictly valid JSON conforming to P0ProblemPackOutputSchema."
            )
            structured_data = provider.generate(prompt=retry_prompt, model=self.model, schema=self.output_schema)
            valid, errors = self.validate_output(structured_data)

            if not valid:
                raise ValueError(f"P0ProblemPackOutputSchema validation failed after 1 retry: {errors}")

        raw_output = f"P0 Problem Pack generated successfully for model={self.model}"
        return raw_output, structured_data
