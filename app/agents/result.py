from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List


@dataclass
class AgentResult:
    agent_name: str
    agent_version: str
    model: str
    prompt_version: str
    prompt_hash: str = ""
    input_hash: str = ""
    output_hash: str = ""
    execution_time_ms: float = 0.0
    raw_output: str = ""
    structured_data: Dict[str, Any] = field(default_factory=dict)
    schema_valid: bool = True
    errors: List[str] = field(default_factory=list)
    quarantined: bool = False
