from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List
from sqlalchemy.orm import Session


@dataclass
class AgentContext:
    submission_id: str
    student_id: Optional[str] = None
    lab_round_id: Optional[str] = None
    c_sources: Dict[int, str] = field(default_factory=dict)  # program_number -> source_code
    s0_static_results: Dict[int, Dict[str, Any]] = field(default_factory=dict)  # program_number -> static.json
    problem_pack_payload: Dict[str, Any] = field(default_factory=dict)
    ocr_transcriptions: Dict[int, Dict[str, Any]] = field(default_factory=dict)
    previous_agent_outputs: Dict[str, Dict[str, Any]] = field(default_factory=dict)  # agent_name -> output_json
    teacher_overrides: List[Dict[str, Any]] = field(default_factory=list)
    db: Optional[Session] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
