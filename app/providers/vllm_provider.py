import json
import httpx
from typing import Dict, Any, Optional, Type
from pydantic import BaseModel
from app.providers.base import BaseModelProvider


class VLLMProvider(BaseModelProvider):
    """
    vLLM Model Provider.
    Interfaces with vLLM / OpenAI-compatible chat completion endpoints (default: http://localhost:8000/v1).
    """

    def __init__(self, base_url: str = "http://localhost:8000/v1", timeout_sec: float = 2.0):
        self.base_url = base_url
        self.timeout_sec = timeout_sec

    def generate(
        self,
        prompt: str,
        model: str,
        schema: Optional[Type[BaseModel]] = None
    ) -> Dict[str, Any]:
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": "You are an expert C code evaluator. Respond strictly in valid JSON format."},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.1,
            "response_format": {"type": "json_object"}
        }

        try:
            response = httpx.post(url, json=payload, timeout=self.timeout_sec)
            response.raise_for_status()
            data = response.json()
            content = data["choices"][0]["message"]["content"]

            parsed = json.loads(content)
            if schema:
                validated = schema.model_validate(parsed)
                return validated.model_dump()
            return parsed
        except Exception as exc:
            return {"error": str(exc), "status": "vllm_connection_failed"}
