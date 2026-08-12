import pytest
from pydantic import BaseModel, Field

from app.providers import (
    BaseModelProvider, MockProvider, OllamaProvider, VLLMProvider, get_model_provider
)


class SampleAgentSchema(BaseModel):
    score: int = Field(ge=0, le=100)
    passed: bool
    summary: str
    issues: list


def test_mock_provider_generation():
    provider = MockProvider()
    res = provider.generate("Evaluate code...", model="mock-model", schema=SampleAgentSchema)

    assert isinstance(res, dict)
    assert res["score"] == 90
    assert res["passed"] is True
    assert isinstance(res["issues"], list)

    # Test without schema
    raw_res = provider.generate("Test prompt", model="mock-model")
    assert "raw_response" in raw_res


def test_provider_factory():
    p_mock = get_model_provider("mock")
    assert isinstance(p_mock, MockProvider)

    p_ollama = get_model_provider("ollama")
    assert isinstance(p_ollama, OllamaProvider)

    p_vllm = get_model_provider("vllm")
    assert isinstance(p_vllm, VLLMProvider)


def test_ollama_provider_payload_construction():
    p_ollama = OllamaProvider("http://localhost:11434", timeout_sec=0.1)
    res = p_ollama.generate("Test prompt", model="llama3:8b")
    assert isinstance(res, dict)


def test_vllm_provider_payload_construction():
    p_vllm = VLLMProvider("http://localhost:8000/v1", timeout_sec=0.1)
    res = p_vllm.generate("Test prompt", model="mistral-7b")
    assert isinstance(res, dict)
