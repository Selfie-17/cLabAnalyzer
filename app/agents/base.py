import time
import hashlib
from typing import Dict, Any, List, Optional, Type, Tuple
from pydantic import BaseModel, ValidationError

from app.agents.context import AgentContext
from app.agents.result import AgentResult
from app.agents.trace import record_agent_trace


class BaseAgent:
    """
    Abstract Base Class for all AI Evaluation Agents (A1–A11).
    """

    name: str = "BaseAgent"
    version: str = "1.0.0"
    model: str = "mock-model"
    prompt_version: str = "v1.0"
    input_schema: Optional[Type[BaseModel]] = None
    output_schema: Optional[Type[BaseModel]] = None
    dependencies: List[str] = []
    routing_rules: Dict[str, Any] = {"default_tier": 1}

    def get_prompt_text(self, context: AgentContext) -> str:
        return f"Agent {self.name} prompt version {self.prompt_version}"

    def compute_prompt_hash(self, prompt_text: str) -> str:
        return hashlib.sha256(prompt_text.encode("utf-8")).hexdigest()

    def validate_output(self, output_dict: Dict[str, Any]) -> Tuple[bool, List[str]]:
        if not self.output_schema:
            return True, []
        try:
            self.output_schema.model_validate(output_dict)
            return True, []
        except ValidationError as e:
            return False, [str(err) for err in e.errors()]

    def run(self, context: AgentContext) -> AgentResult:
        start_time = time.time()
        prompt = self.get_prompt_text(context)
        prompt_hash = self.compute_prompt_hash(prompt)

        try:
            raw_output, structured_data = self.process(context)
            valid, schema_errors = self.validate_output(structured_data)

            elapsed_ms = (time.time() - start_time) * 1000.0
            input_hash = hashlib.sha256(str(context.submission_id).encode("utf-8")).hexdigest()
            output_hash = hashlib.sha256(str(structured_data).encode("utf-8")).hexdigest()

            result = AgentResult(
                agent_name=self.name,
                agent_version=self.version,
                model=self.model,
                prompt_version=self.prompt_version,
                prompt_hash=prompt_hash,
                input_hash=input_hash,
                output_hash=output_hash,
                execution_time_ms=elapsed_ms,
                raw_output=raw_output,
                structured_data=structured_data,
                schema_valid=valid,
                errors=schema_errors,
                quarantined=not valid
            )
            record_agent_trace({
                "agent_name": self.name,
                "model": self.model,
                "input": {
                    "submission_id": context.submission_id,
                    "student_id": context.student_id,
                    "lab_round_id": context.lab_round_id,
                    "c_sources": context.c_sources,
                    "s0_static_results": context.s0_static_results,
                    "problem_pack_payload": context.problem_pack_payload,
                    "ocr_transcriptions": context.ocr_transcriptions,
                    "previous_agent_outputs": context.previous_agent_outputs,
                    "metadata": context.metadata,
                },
                "agent_raw_output": raw_output,
                "structured_output": structured_data,
                "schema_validation": "YES" if valid else "NO",
                "validation_errors": schema_errors,
                "retry_count": 0,
                "telemetry": {
                    "execution_time_ms": elapsed_ms,
                    "prompt_hash": prompt_hash,
                    "input_hash": input_hash,
                    "output_hash": output_hash,
                },
            })
            return result

        except Exception as exc:
            err_str = str(exc)
            if any(term in err_str for term in ["429", "RESOURCE_EXHAUSTED", "quota", "GenerateRequestsPerDayPerModel-FreeTier"]):
                raise exc
            elapsed_ms = (time.time() - start_time) * 1000.0
            return AgentResult(
                agent_name=self.name,
                agent_version=self.version,
                model=self.model,
                prompt_version=self.prompt_version,
                prompt_hash=prompt_hash,
                execution_time_ms=elapsed_ms,
                raw_output="",
                structured_data={},
                schema_valid=False,
                errors=[str(exc)],
                quarantined=True
            )

    def process(self, context: AgentContext) -> Tuple[str, Dict[str, Any]]:
        """To be implemented by concrete subclasses (A1..A11)."""
        raise NotImplementedError("Subclasses must implement process()")
