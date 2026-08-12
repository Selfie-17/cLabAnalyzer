"""
Agent Framework Package
Exports BaseAgent, AgentContext, AgentResult, AgentRegistry, and AgentRouter.
"""
from app.agents.context import AgentContext
from app.agents.result import AgentResult
from app.agents.base import BaseAgent
from app.agents.registry import AgentRegistry
from app.agents.router import AgentRouter
from app.agents.demo_agent import A0_HealthCheckAgent
from app.agents.p0_problem_pack import P0ProblemPackAgent
from app.agents.a1_standards_auditor import A1StandardsAuditorAgent
from app.agents.a2_logic_auditor import A2LogicAuditorAgent
from app.agents.a3_report_auditor import A3ReportAuditorAgent
from app.agents.a4_honesty_auditor import A4HonestyAuditorAgent
from app.agents.a5_concept_prober import A5ConceptProberAgent
from app.agents.a6_novelty_assessor import A6NoveltyAssessorAgent
from app.agents.a7_capability_classifier import A7CapabilityClassifierAgent
from app.agents.a8_viva_composer import A8VivaComposerAgent
from app.agents.a9_student_report import A9StudentReportAgent
from app.agents.a10_classroom_diagnostician import A10ClassroomDiagnosticianAgent
from app.agents.a11_cross_class_comparator import A11CrossClassComparatorAgent

__all__ = [
    "AgentContext", "AgentResult", "BaseAgent",
    "AgentRegistry", "AgentRouter", "A0_HealthCheckAgent",
    "P0ProblemPackAgent",
    "A1StandardsAuditorAgent", "A2LogicAuditorAgent", "A3ReportAuditorAgent",
    "A4HonestyAuditorAgent", "A5ConceptProberAgent", "A6NoveltyAssessorAgent",
    "A7CapabilityClassifierAgent", "A8VivaComposerAgent", "A9StudentReportAgent",
    "A10ClassroomDiagnosticianAgent", "A11CrossClassComparatorAgent"
]





