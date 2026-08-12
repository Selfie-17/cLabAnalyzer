import json
import typing
from typing import Dict, Any, Optional, Type
from pydantic import BaseModel
from app.providers.base import BaseModelProvider


def _generate_mock_value(annotation: Any, field_name: str = "") -> Any:
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    fname = field_name.lower()

    if origin is list or annotation is list:
        elem_type = args[0] if args else str
        return [_generate_mock_value(elem_type, field_name)]
    elif origin is dict or annotation is dict or (isinstance(annotation, type) and issubclass(annotation, dict)):
        val_type = args[1] if len(args) > 1 else str
        return {"1": _generate_mock_value(val_type, field_name)}
    elif isinstance(annotation, type) and issubclass(annotation, BaseModel):
        item = {}
        for fn, finfo in annotation.model_fields.items():
            item[fn] = _generate_mock_value(finfo.annotation, fn)
        return item

    ann_str = str(annotation).lower()
    if "int" in ann_str:
        if "line" in fname:
            return 4
        elif "quality" in fname or "pct" not in fname and "score" in fname and ("d1" in fname or "d2" in fname or "d3" in fname or "d4" in fname or "d5" in fname or "d6" in fname or "d7" in fname or "d8" in fname or "dimension" in fname or "logic_quality" in fname):
            return 3
        elif "score" in fname:
            return 90
        return 3

    elif "float" in ann_str:
        return 0.95
    elif "bool" in ann_str:
        return True
    elif "dict" in ann_str:
        return {"1": "Sample transcribed handwritten text."}
    else:
        if "issue_type" in fname:
            return "STYLE"
        elif "severity" in fname:
            return "LOW"
        elif "maintainability" in fname:
            return "EXCELLENT"
        elif "original_line" in fname:
            return "int l = 0;"
        elif "suggested_fix" in fname:
            return "int left_index = 0;"
        elif "rationale" in fname:
            return "Descriptive variable naming improves code maintainability."
        elif "message" in fname:
            return "Variable name 'l' is too short and ambiguous."
        return "EXCELLENT"


class MockProvider(BaseModelProvider):
    """
    Mock Model Provider.
    Generates realistic, schema-compliant responses without requiring any LLM to be installed.
    """

    def generate(
        self,
        prompt: str,
        model: str,
        schema: Optional[Type[BaseModel]] = None
    ) -> Dict[str, Any]:
        
        if schema is not None:
            mock_data = {}
            for field_name, field_info in schema.model_fields.items():
                mock_data[field_name] = _generate_mock_value(field_info.annotation, field_name)

            try:
                validated = schema.model_validate(mock_data)
                return validated.model_dump()
            except Exception:
                return mock_data

        return {"raw_response": f"Mock output generated for prompt: {prompt[:50]}..."}

