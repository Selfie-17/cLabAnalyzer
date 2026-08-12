import base64
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from pydantic import BaseModel

from app.agents.a1_standards_auditor import A1StandardsAuditorAgent
from app.agents.a2_logic_auditor import A2LogicAuditorAgent
from app.agents.a3_report_auditor import A3ReportAuditorAgent
from app.agents.context import AgentContext
from app.config.settings import settings
from app.providers.base import BaseModelProvider
from app.providers.ollama_provider import OllamaProvider
from app.services.a3_ocr import RealA3OCRBackend, extract_pdf_pages_to_images


class DummySchema(BaseModel):
    name: str
    score: int


def test_ollama_timeout_configuration():
    provider = OllamaProvider(connect_timeout=5.0, read_timeout=120.0)
    assert provider.connect_timeout == 5.0
    assert provider.read_timeout == 120.0


def test_ollama_provider_structured_json_schema_format():
    fake_data = {"name": "test", "score": 95, "response": '{"name": "test", "score": 95}'}
    with patch("httpx.Client.post") as mock_post:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = fake_data
        mock_post.return_value = mock_response

        provider = OllamaProvider()
        result = provider.generate(
            prompt="Analyze code",
            model="qwen3:14b",
            schema=DummySchema,
        )

        assert result["name"] == "test"
        assert result["score"] == 95
        assert "_telemetry" in result

        # Check payload format argument sent to httpx
        called_kwargs = mock_post.call_args.kwargs
        json_payload = called_kwargs["json"]
        assert json_payload["model"] == "qwen3:14b"
        assert "properties" in json_payload["format"]


def test_a1_uses_settings_a1_model():
    mock_provider = MagicMock(spec=BaseModelProvider)
    mock_provider.generate.return_value = {
        "style_score": 90,
        "safety_score": 95,
        "maintainability": "EXCELLENT",
        "standards_issues": [],
        "line_specific_corrections": [],
    }

    with patch("app.agents.a1_standards_auditor.get_model_provider", return_value=mock_provider):
        agent = A1StandardsAuditorAgent()
        context = AgentContext(
            submission_id="sub-a1-test",
            c_sources={1: "int main() { return 0; }"},
        )
        agent.run(context)
        assert mock_provider.generate.call_args.kwargs["model"] == settings.A1_MODEL


def test_a2_uses_settings_a2_model():
    mock_provider = MagicMock(spec=BaseModelProvider)
    mock_provider.generate.return_value = {
        "logic_score": 88,
        "algorithm_correctness": "CORRECT",
        "edge_case_handling": [],
        "logical_flaws": [],
        "complexity_analysis": {
            "time_complexity": "O(N)",
            "space_complexity": "O(1)",
            "optimal_time_complexity": "O(N)",
            "optimal_space_complexity": "O(1)",
        },
    }

    with patch("app.agents.a2_logic_auditor.get_model_provider", return_value=mock_provider):
        agent = A2LogicAuditorAgent()
        context = AgentContext(
            submission_id="sub-a2-test",
            c_sources={1: "int main() { return 0; }"},
        )
        agent.run(context)
        assert mock_provider.generate.call_args.kwargs["model"] == settings.A2_MODEL


def test_invalid_json_retry_and_quarantine_after_second_failure():
    invalid_response = {"style_score": "INVALID"}

    mock_provider = MagicMock(spec=BaseModelProvider)
    mock_provider.generate.return_value = invalid_response

    with patch("app.agents.a1_standards_auditor.get_model_provider", return_value=mock_provider):
        agent = A1StandardsAuditorAgent()
        context = AgentContext(
            submission_id="sub-a1-retry-test",
            c_sources={1: "int main() { return 0; }"},
        )
        res = agent.run(context)
        assert res.quarantined is True
        assert res.schema_valid is False
        assert mock_provider.generate.call_count == 2


def test_base64_image_generation_and_pdf_multi_page(tmp_path):
    import fitz

    doc = fitz.open()
    page1 = doc.new_page()
    page1.insert_text((50, 50), "Handwritten Page 1 Test")
    page2 = doc.new_page()
    page2.insert_text((50, 50), "Handwritten Page 2 Test")

    pdf_path = tmp_path / "test_report.pdf"
    doc.save(str(pdf_path))
    doc.close()

    pages = extract_pdf_pages_to_images(str(pdf_path))
    assert len(pages) == 2
    assert pages[0]["page_number"] == 1
    assert pages[1]["page_number"] == 2
    assert len(pages[0]["image_base64"]) > 100
    assert pages[0]["mime_type"] == "image/png"


def test_a3_real_vision_request_contains_images_and_model():
    mock_provider = MagicMock(spec=BaseModelProvider)
    mock_provider.generate.return_value = {
        "page_number": 1,
        "implementation_mode": "REAL IMPLEMENTATION",
        "transcription": "Sample transcribed text from VLM",
        "program": "Program 1",
        "aim": "Demonstrate binary search",
        "algorithm": "Binary search algorithm",
        "output": "Index: 3",
        "diagrams": ["FLOWCHART"],
        "ambiguities": [],
        "confidence": 0.95,
        "image_path": "page1.png",
    }

    backend = RealA3OCRBackend(mock_provider)
    res = backend.extract(
        report_pages=[{"page_number": 1, "image_base64": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "mapped_program_number": 1}],
        c_sources={1: "int main() { return 0; }"},
    )

    assert res.implementation_mode == "REAL IMPLEMENTATION"
    assert res.confidence == 0.95
    assert mock_provider.generate.call_args.kwargs["model"] == settings.A3_MODEL
    assert mock_provider.generate.call_args.kwargs["images"] is not None
    assert len(mock_provider.generate.call_args.kwargs["images"]) == 1


def test_ollama_telemetry_persisted():
    provider = OllamaProvider()
    fake_data = {
        "model": "qwen3:14b",
        "response": '{"name": "test", "score": 100}',
        "total_duration": 1500000000,
        "load_duration": 100000000,
        "prompt_eval_count": 50,
        "prompt_eval_duration": 300000000,
        "eval_count": 80,
        "eval_duration": 1100000000,
    }

    with patch("httpx.Client.post") as mock_post:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = fake_data
        mock_post.return_value = mock_response

        res = provider.generate("Test prompt", model="qwen3:14b", schema=DummySchema)
        assert "_telemetry" in res
        telemetry = res["_telemetry"]
        assert telemetry["total_duration_ms"] == 1500.0
        assert telemetry["prompt_eval_count"] == 50
        assert telemetry["eval_count"] == 80
