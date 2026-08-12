import json
import httpx
from typing import Dict, Any, Optional, Type, List
from pydantic import BaseModel

from app.config.settings import settings
from app.providers.base import BaseModelProvider


class OllamaProvider(BaseModelProvider):
    """
    Ollama Model Provider.
    Interfaces with Ollama HTTP endpoints (default: http://localhost:11434/api/generate).
    Supports structured JSON schema output, vision/image payloads, configurable timeouts,
    and timing/token telemetry.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout_sec: Optional[float] = None,
        connect_timeout: Optional[float] = None,
        read_timeout: Optional[float] = None,
    ):
        self.base_url = base_url or getattr(settings, "OLLAMA_BASE_URL", "http://localhost:11434")
        default_conn = timeout_sec if timeout_sec is not None else getattr(settings, "OLLAMA_CONNECT_TIMEOUT", 10.0)
        default_read = timeout_sec if timeout_sec is not None else getattr(settings, "OLLAMA_READ_TIMEOUT", 180.0)
        self.connect_timeout = connect_timeout if connect_timeout is not None else default_conn
        self.read_timeout = read_timeout if read_timeout is not None else default_read


    def generate(
        self,
        prompt: str,
        model: str,
        schema: Optional[Type[BaseModel]] = None,
        images: Optional[List[str]] = None,
        system_prompt: Optional[str] = None,
    ) -> Dict[str, Any]:
        url = f"{self.base_url}/api/generate"

        # Determine native JSON schema format for Ollama if schema is provided
        if schema:
            try:
                format_value = schema.model_json_schema()
            except Exception:
                format_value = "json"
        else:
            format_value = "json"

        payload: Dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "format": format_value,
        }

        if system_prompt:
            payload["system"] = system_prompt

        if images:
            payload["images"] = images

        timeout = httpx.Timeout(
            connect=self.connect_timeout,
            read=self.read_timeout,
            write=60.0,
            pool=60.0,
        )

        try:
            with httpx.Client(timeout=timeout) as client:
                response = client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()

            response_text = data.get("response", "{}")

            # Extract Ollama timing & token telemetry
            telemetry = {
                "model_returned": data.get("model", model),
                "total_duration_ms": round(data.get("total_duration", 0) / 1e6, 2) if data.get("total_duration") else 0.0,
                "load_duration_ms": round(data.get("load_duration", 0) / 1e6, 2) if data.get("load_duration") else 0.0,
                "prompt_eval_count": data.get("prompt_eval_count", 0),
                "prompt_eval_duration_ms": round(data.get("prompt_eval_duration", 0) / 1e6, 2) if data.get("prompt_eval_duration") else 0.0,
                "eval_count": data.get("eval_count", 0),
                "eval_duration_ms": round(data.get("eval_duration", 0) / 1e6, 2) if data.get("eval_duration") else 0.0,
                "status_code": response.status_code,
            }

            parsed = json.loads(response_text)
            if schema:
                validated = schema.model_validate(parsed)
                result_dict = validated.model_dump()
                result_dict["_telemetry"] = telemetry
                return result_dict

            if isinstance(parsed, dict):
                parsed["_telemetry"] = telemetry
            return parsed

        except Exception as exc:
            if schema:
                return {
                    "raw_response": f"Ollama connection error: {exc}",
                    "error": str(exc),
                    "model_requested": model,
                }
            return {
                "error": str(exc),
                "status": "ollama_connection_failed",
                "model_requested": model,
            }
