import os
import json
import time
import hashlib
import base64
from typing import Dict, Any, Optional, Type, List
from pydantic import BaseModel, ValidationError

from app.config.settings import settings
from app.providers.base import BaseModelProvider
from app.providers.trace import record_provider_trace

try:
    from google import genai
    from google.genai import types
    HAS_GOOGLE_GENAI = True
except ImportError:
    HAS_GOOGLE_GENAI = False
    # Keep the module patchable in environments where the optional SDK is absent.
    # This also lets callers receive the more useful missing-key error first.
    from types import SimpleNamespace
    genai = SimpleNamespace(Client=None)
    types = SimpleNamespace(
        GenerateContentConfig=staticmethod(lambda **kwargs: kwargs),
        Part=SimpleNamespace(from_bytes=staticmethod(lambda **kwargs: kwargs)),
    )


class GeminiProvider(BaseModelProvider):
    """
    Primary AI Provider leveraging Gemini 3.6 Flash via official Google GenAI SDK.
    Supports system instructions, multimodal inputs (images/PDFs), Pydantic structured output,
    prompt/input/output telemetry hashing, and strict backend-only API key handling.
    """

    def __init__(self, api_key: Optional[str] = None):
        if api_key is not None:
            self.api_key = api_key
        else:
            self.api_key = getattr(settings, "GEMINI_API_KEY", "") or os.environ.get("GEMINI_API_KEY", "")

    def _get_client(self):
        effective_key = self.api_key
        if not effective_key:
            raise ValueError(
                "GEMINI_API_KEY environment variable is missing or empty. "
                "Configure GEMINI_API_KEY in backend environment (.env)."
            )
        if not HAS_GOOGLE_GENAI and getattr(genai, "Client", None) is None:
            raise ImportError("The 'google-genai' package is not installed. Run 'pip install google-genai'.")
        return genai.Client(api_key=effective_key)

    def _prepare_parts(self, prompt: str, images: Optional[List[str]] = None) -> List[Any]:
        contents: List[Any] = [prompt]
        
        if not images:
            return contents

        for item in images:
            try:
                # Handle base64 data URIs or raw base64 strings
                mime_type = "image/png"
                raw_b64 = item

                if item.startswith("data:"):
                    header, raw_b64 = item.split(",", 1)
                    if ";" in header:
                        mime_type = header.split(";")[0].replace("data:", "")

                if os.path.exists(item):
                    with open(item, "rb") as f:
                        data_bytes = f.read()
                    if item.lower().endswith(".pdf"):
                        mime_type = "application/pdf"
                    elif item.lower().endswith(".jpg") or item.lower().endswith(".jpeg"):
                        mime_type = "image/jpeg"
                else:
                    data_bytes = base64.b64decode(raw_b64)

                if HAS_GOOGLE_GENAI:
                    part = types.Part.from_bytes(data=data_bytes, mime_type=mime_type)
                    contents.append(part)
            except Exception:
                # If decoding fails, append raw item as text string
                contents.append(str(item))

        return contents

    def generate(
        self,
        prompt: str,
        model: str,
        schema: Optional[Type[BaseModel]] = None,
        images: Optional[List[str]] = None,
        system_prompt: Optional[str] = None,
    ) -> Dict[str, Any]:
        start_time = time.time()
        effective_model = model or getattr(settings, "GEMINI_MODEL", "gemini-3.6-flash")

        # Telemetry Hashing
        prompt_hash = hashlib.sha256((system_prompt or "" + prompt).encode("utf-8")).hexdigest()
        input_hash = hashlib.sha256((prompt + str(images or [])).encode("utf-8")).hexdigest()

        try:
            client = self._get_client()

            # Build config without deprecated sampling params (no temperature, top_p, top_k)
            config_params: Dict[str, Any] = {}
            if system_prompt:
                config_params["system_instruction"] = system_prompt

            if schema:
                config_params["response_mime_type"] = "application/json"
                config_params["response_schema"] = schema

            config = types.GenerateContentConfig(**config_params)
            contents = self._prepare_parts(prompt, images)

            # Call Gemini API directly (no long sleep loops on 429 quota exhaustion)
            try:
                response = client.models.generate_content(
                    model=effective_model,
                    contents=contents,
                    config=config,
                )
            except Exception as exc:
                # Immediately raise 429 / RESOURCE_EXHAUSTED so the stage boundary can halt gracefully
                err_str = str(exc)
                if any(term in err_str for term in ["429", "RESOURCE_EXHAUSTED", "quota", "GenerateRequestsPerDayPerModel-FreeTier"]):
                    raise exc
                raise exc

            elapsed_ms = round((time.time() - start_time) * 1000.0, 2)
            raw_text = response.text or "{}"
            output_hash = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()

            telemetry = {
                "provider": "GeminiProvider",
                "configured_model": effective_model,
                "actual_model": effective_model,
                "http_success": True,
                "mock_or_real": "real",
                "prompt_hash": prompt_hash,
                "input_hash": input_hash,
                "output_hash": output_hash,
                "execution_time_ms": elapsed_ms,
            }
            clean_text = (raw_text or "").strip()
            if clean_text.startswith("```"):
                import re
                clean_text = re.sub(r"^```(?:json)?\s*", "", clean_text, flags=re.IGNORECASE)
                clean_text = re.sub(r"\s*```$", "", clean_text)
                clean_text = clean_text.strip()

            try:
                parsed = json.loads(clean_text)
            except Exception:
                parsed = {"raw_output": raw_text}

            record_provider_trace({
                "provider": "GeminiProvider",
                "model": effective_model,
                "system_prompt": system_prompt or "",
                "dynamic_prompt": prompt,
                "request_metadata": {"has_images": bool(images), "schema": schema.__name__ if schema else None},
                "raw_model_response": raw_text,
                "parsed_response": parsed,
                "schema_validation": "PENDING" if schema else "N/A",
                "retry_count": 0,
                "telemetry": telemetry,
            })

            if schema:
                if isinstance(parsed, dict) and "raw_output" not in parsed:
                    validated = schema.model_validate(parsed)
                    result_dict = validated.model_dump()
                    result_dict["_telemetry"] = telemetry
                    return result_dict
                elif isinstance(parsed, dict) and "raw_output" in parsed:
                    raise ValueError(f"Gemini response could not be parsed as valid JSON for schema {schema.__name__}: {raw_text}")
                else:
                    raise ValueError(f"Gemini output is not a JSON object: {raw_text}")

            if isinstance(parsed, dict):
                parsed["_telemetry"] = telemetry
            return parsed

        except Exception as exc:
            err_str = str(exc)
            if any(term in err_str for term in ["429", "RESOURCE_EXHAUSTED", "quota", "GenerateRequestsPerDayPerModel-FreeTier"]):
                record_provider_trace({
                    "provider": "GeminiProvider", "model": effective_model,
                    "system_prompt": system_prompt or "", "dynamic_prompt": prompt,
                    "request_metadata": {"has_images": bool(images), "schema": schema.__name__ if schema else None},
                    "raw_model_response": None, "parsed_response": None,
                    "schema_validation": "NOT_RUN", "retry_count": 0,
                    "telemetry": {"provider": "GeminiProvider", "configured_model": effective_model, "http_success": False, "error": err_str},
                })
                raise exc
            elapsed_ms = round((time.time() - start_time) * 1000.0, 2)
            telemetry = {
                "provider": "GeminiProvider",
                "configured_model": effective_model,
                "actual_model": effective_model,
                "http_success": False,
                "mock_or_real": "error",
                "prompt_hash": prompt_hash,
                "input_hash": input_hash,
                "output_hash": "",
                "execution_time_ms": elapsed_ms,
                "error": str(exc),
            }
            record_provider_trace({
                "provider": "GeminiProvider", "model": effective_model,
                "system_prompt": system_prompt or "", "dynamic_prompt": prompt,
                "request_metadata": {"has_images": bool(images), "schema": schema.__name__ if schema else None},
                "raw_model_response": None, "parsed_response": None,
                "schema_validation": "NOT_RUN", "retry_count": 0, "telemetry": telemetry,
            })

            if schema:
                # Return error dict that will trigger schema validation retry flow in Agent
                return {
                    "raw_response": f"Gemini connection/generation error: {exc}",
                    "error": str(exc),
                    "model_requested": effective_model,
                    "_telemetry": telemetry,
                }
            return {
                "error": str(exc),
                "status": "gemini_api_failed",
                "model_requested": effective_model,
                "_telemetry": telemetry,
            }
