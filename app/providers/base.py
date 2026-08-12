from typing import Dict, Any, Optional, Type, List
from pydantic import BaseModel


class BaseModelProvider:
    """
    Abstract Base Class for Model Providers.
    Exposes a unified interface for generating structured AI responses.
    """

    def generate(
        self,
        prompt: str,
        model: str,
        schema: Optional[Type[BaseModel]] = None,
        images: Optional[List[str]] = None,
        system_prompt: Optional[str] = None,
    ) -> Dict[str, Any]:
        raise NotImplementedError("Subclasses must implement generate()")
