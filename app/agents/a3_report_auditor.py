from typing import List, Dict, Any, Tuple
from pydantic import BaseModel, Field

from app.config.settings import settings
from app.agents.base import BaseAgent
from app.agents.context import AgentContext
from app.agents.registry import AgentRegistry
from app.services.a3_ocr import select_a3_ocr_backend



class ReportDiscrepancyItem(BaseModel):
    discrepancy_type: str = Field(description="Type of report discrepancy (e.g. MISSING_STEPS, DIAGRAM_MISMATCH)")
    description: str = Field(description="Explanation of discrepancy")
    page_number: int = Field(description="Page number where discrepancy occurs")


class A3ReportOutputSchema(BaseModel):
    implementation_mode: str = Field(description="SIMULATION or REAL IMPLEMENTATION")
    backend_name: str = Field(description="Backend used for OCR extraction")
    confidence: float = Field(ge=0.0, le=1.0, description="Overall OCR confidence")
    ocr_score: int = Field(ge=0, le=100, description="Handwritten OCR transcription quality score (0-100)")
    transcribed_text: Dict[str, str] = Field(default_factory=dict, description="Transcribed text per page number")
    page_analyses: List[Dict[str, Any]] = Field(default_factory=list, description="Per-page transcription details")
    diagram_found: bool = Field(description="Whether a flowchart or block diagram was detected")
    diagram_type: str = Field(description="Diagram classification: FLOWCHART, BLOCK_DIAGRAM, NONE")
    diagram_code_consistency_score: int = Field(ge=0, le=100, description="Consistency score between diagram and C code (0-100)")
    report_authenticity: str = Field(description="Report authenticity rating: HIGH, MEDIUM, LOW_SUSPECTED")
    ambiguities: List[str] = Field(default_factory=list, description="Ambiguous report areas that may need human review")
    human_review_required: bool = Field(description="Whether the page set requires teacher review")
    benchmark: Dict[str, Any] = Field(default_factory=dict, description="OCR benchmark summary")
    retry_count: int = Field(ge=0, description="Number of retry passes used")
    notes: List[str] = Field(default_factory=list)
    discrepancies: List[ReportDiscrepancyItem] = Field(default_factory=list)


@AgentRegistry.register
class A3ReportAuditorAgent(BaseAgent):
    name = "A3_ReportAuditor"
    version = "1.0.0"
    model = "tier1-vision-ocr-model"
    prompt_version = "v1.0"
    output_schema = A3ReportOutputSchema
    dependencies = []
    routing_rules = {"tier": 1}

    def get_prompt_text(self, context: AgentContext) -> str:
        from app.prompts.loader import get_agent_system_prompt
        system_prompt = get_agent_system_prompt("A3")

        pages = getattr(context, "report_pages", None) or context.metadata.get("report_pages", [])
        pages_summary = []
        if isinstance(pages, dict):
            for pnum, page_info in pages.items():
                pages_summary.append(f"Page {pnum}: {page_info}")
        elif isinstance(pages, list):
            for p in pages:
                if isinstance(p, dict):
                    pages_summary.append(f"Page {p.get('page_number', 1)}: {p}")
                else:
                    pages_summary.append(str(p))

        pages_text = "\n".join(pages_summary) if pages_summary else "No report pages provided."

        return f"{system_prompt}\n\nREPORT PAGES TO TRANSCRIBE & AUDIT:\n{pages_text}"


    def process(self, context: AgentContext) -> Tuple[str, Dict[str, Any]]:
        self.model = getattr(settings, "A3_MODEL", getattr(settings, "OCR_MODEL", "qwen3-vl:8b"))
        report_pages = context.metadata.get("report_pages", []) or getattr(context, "report_pages", []) or []
        c_sources = context.c_sources or {}
        backend = select_a3_ocr_backend()




        first_pass = backend.extract(report_pages, c_sources, retry_pass=0)
        final_bundle = first_pass
        if first_pass.confidence < 0.75:
            retry_bundle = backend.extract(report_pages, c_sources, retry_pass=1)
            final_bundle = retry_bundle if retry_bundle.confidence >= first_pass.confidence else first_pass

        if final_bundle.confidence < 0.75:
            final_bundle = final_bundle.model_copy(update={"human_review_required": True})

        structured_data = final_bundle.model_dump()
        raw_output = (
            f"A3 OCR Audit [{structured_data.get('implementation_mode')}]: "
            f"OCR Score={structured_data.get('ocr_score')}, "
            f"Confidence={structured_data.get('confidence')}, "
            f"DiagramType={structured_data.get('diagram_type')}"
        )
        return raw_output, structured_data
