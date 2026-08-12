from typing import Optional
from app.config.settings import settings
from app.providers.base import BaseModelProvider
from app.providers.mock_provider import MockProvider
from app.providers.ollama_provider import OllamaProvider
from app.providers.vllm_provider import VLLMProvider
from app.providers.gemini_provider import GeminiProvider


def get_model_provider(provider_name: Optional[str] = None) -> BaseModelProvider:
    """
    Factory function returning active model provider based on configuration or argument.
    Supported: 'gemini', 'mock', 'ollama', 'vllm'.
    """
    target = (provider_name or settings.MODEL_PROVIDER).lower().strip()

    if target == "gemini":
        return GeminiProvider()
    elif target == "ollama":
        return OllamaProvider()
    elif target == "vllm":
        return VLLMProvider()
    else:
        return MockProvider()
