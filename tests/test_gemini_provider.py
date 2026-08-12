import pytest
from unittest.mock import MagicMock, patch
from pydantic import BaseModel, Field

from app.config.settings import settings
from app.providers.gemini_provider import GeminiProvider
from app.providers.factory import get_model_provider
from app.providers.trace import begin_trace_capture, end_trace_capture


class DemoOutputSchema(BaseModel):
    score: int = Field(description="Score between 0 and 100")
    status: str = Field(description="Status string")


def test_gemini_provider_factory_resolution():
    with patch.object(settings, "MODEL_PROVIDER", "gemini"):
        provider = get_model_provider()
        assert isinstance(provider, GeminiProvider)


def test_gemini_provider_missing_key_raises_error():
    provider = GeminiProvider(api_key="")
    with pytest.raises(ValueError, match="GEMINI_API_KEY environment variable is missing"):
        provider._get_client()


@patch("app.providers.gemini_provider.genai.Client")
def test_gemini_provider_successful_generate(mock_client_cls):
    mock_client_inst = MagicMock()
    mock_response = MagicMock()
    mock_response.text = '{"score": 95, "status": "EXCELLENT"}'
    mock_client_inst.models.generate_content.return_value = mock_response
    mock_client_cls.return_value = mock_client_inst

    provider = GeminiProvider(api_key="test-mock-api-key")
    res = provider.generate(
        prompt="Audit C Code",
        model="gemini-3.6-flash",
        schema=DemoOutputSchema,
        system_prompt="You are a C language evaluator."
    )

    assert res["score"] == 95
    assert res["status"] == "EXCELLENT"
    assert "_telemetry" in res
    assert res["_telemetry"]["provider"] == "GeminiProvider"
    assert res["_telemetry"]["configured_model"] == "gemini-3.6-flash"
    assert res["_telemetry"]["mock_or_real"] == "real"


@patch("app.providers.gemini_provider.genai.Client")
def test_provider_trace_keeps_raw_response_separate_from_parsed_output(mock_client_cls):
    client = MagicMock()
    response = MagicMock()
    response.text = '{"score": 95, "status": "EXCELLENT"}'
    client.models.generate_content.return_value = response
    mock_client_cls.return_value = client

    token = begin_trace_capture()
    parsed = GeminiProvider(api_key="test-key").generate("Audit", "gemini-3.6-flash", DemoOutputSchema)
    trace = end_trace_capture(token)[0]

    assert trace["raw_model_response"] == response.text
    assert trace["parsed_response"] == {"score": 95, "status": "EXCELLENT"}
    assert trace["raw_model_response"] != parsed
