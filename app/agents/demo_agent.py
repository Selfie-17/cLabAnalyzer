from typing import Tuple, Dict, Any
from pydantic import BaseModel, Field

from app.agents.base import BaseAgent
from app.agents.context import AgentContext
from app.agents.registry import AgentRegistry


class HealthCheckOutputSchema(BaseModel):
    status: str = Field(description="Health status")
    checks_passed: int = Field(description="Number of checks passed")
    confidence: float = Field(description="Agent confidence score")


@AgentRegistry.register
class A0_HealthCheckAgent(BaseAgent):
    name = "A0_HealthCheck"
    version = "1.0.0"
    model = "mock-tier1"
    prompt_version = "v1.0"
    output_schema = HealthCheckOutputSchema
    dependencies = []
    routing_rules = {"tier": 1}

    def process(self, context: AgentContext) -> Tuple[str, Dict[str, Any]]:
        raw_text = "Health check verification completed successfully."
        structured = {
            "status": "PASSED",
            "checks_passed": 5,
            "confidence": 0.99
        }
        return raw_text, structured
