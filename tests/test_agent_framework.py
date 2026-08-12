import pytest
from typing import Tuple, Dict, Any
from pydantic import BaseModel, Field

from app.agents import BaseAgent, AgentContext, AgentResult, AgentRegistry, AgentRouter, A0_HealthCheckAgent


class SampleOutputSchema(BaseModel):
    score: int = Field(ge=0, le=100)
    summary: str


@AgentRegistry.register
class DummyAgentA1(BaseAgent):
    name = "A1_Standards_Test"
    version = "1.0.0"
    model = "mock-t1"
    prompt_version = "v1.0"
    output_schema = SampleOutputSchema
    dependencies = []


@AgentRegistry.register
class DummyAgentA2(BaseAgent):
    name = "A2_Logic_Test"
    version = "1.0.0"
    model = "mock-t1"
    prompt_version = "v1.0"
    output_schema = SampleOutputSchema
    dependencies = []


@AgentRegistry.register
class DummyAgentA4(BaseAgent):
    name = "A4_Honesty_Test"
    version = "1.0.0"
    model = "mock-t2"
    prompt_version = "v1.0"
    output_schema = SampleOutputSchema
    dependencies = ["A1_Standards_Test", "A2_Logic_Test"]


def test_agent_registry_and_lookup():
    registered = AgentRegistry.list_agents()
    assert "A0_HealthCheck" in registered
    assert "A1_Standards_Test" in registered
    assert "A4_Honesty_Test" in registered

    agent_inst = AgentRegistry.create_agent("A0_HealthCheck")
    assert agent_inst is not None
    assert agent_inst.name == "A0_HealthCheck"


def test_agent_execution_and_schema_validation():
    agent = A0_HealthCheckAgent()
    ctx = AgentContext(submission_id="sub-123")
    res = agent.run(ctx)

    assert res.agent_name == "A0_HealthCheck"
    assert res.schema_valid is True
    assert res.quarantined is False
    assert res.structured_data["status"] == "PASSED"
    assert res.execution_time_ms > 0
    assert len(res.prompt_hash) == 64


def test_agent_schema_validation_failure():
    class InvalidOutputAgent(BaseAgent):
        name = "InvalidAgent"
        output_schema = SampleOutputSchema

        def process(self, context: AgentContext) -> Tuple[str, Dict[str, Any]]:
            # Invalid score type (string instead of int ge=0)
            return "raw", {"score": -50, "summary": "Invalid score"}

    agent = InvalidOutputAgent()
    ctx = AgentContext(submission_id="sub-456")
    res = agent.run(ctx)

    assert res.schema_valid is False
    assert res.quarantined is True
    assert len(res.errors) > 0


def test_agent_router_topological_sort():
    requested_agents = ["A4_Honesty_Test", "A1_Standards_Test", "A2_Logic_Test"]
    ordered = AgentRouter.get_execution_order(requested_agents)

    # A4 depends on A1 and A2, so A4 must appear AFTER both A1 and A2
    a1_idx = ordered.index("A1_Standards_Test")
    a2_idx = ordered.index("A2_Logic_Test")
    a4_idx = ordered.index("A4_Honesty_Test")

    assert a4_idx > a1_idx
    assert a4_idx > a2_idx
