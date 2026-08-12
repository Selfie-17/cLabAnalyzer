from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

from pydantic import BaseModel, Field

from app.agents.base import BaseAgent
from app.agents.context import AgentContext
from app.agents.registry import AgentRegistry


class A8VivaQuestionSchema(BaseModel):
    question_id: str = Field(description="Unique identifier for the question (e.g. Q1, Q2)")
    stage: str = Field(description="Stage 1 - Recall, Stage 2 - Twist, Stage 3 - Transfer, or Verification")
    question: str = Field(description="The viva question prompt to ask the student")
    model_answer: str = Field(description="The ideal baseline model answer")
    must_contain: List[str] = Field(description="Key terminology or concepts that must be present in response")
    must_contain_element: str = Field(default="", description="Key must-contain element text")
    follow_up: str = Field(description="Follow-up question if student gives a partial answer")
    rescue_prompt: str = Field(description="Simplifying hint or rescue prompt if student struggles")
    concept: str = Field(description="Target C programming concept evaluated")
    code_reference: str = Field(description="Reference to line number or code block in student submission")
    source_code_reference: str = Field(default="", description="Source code line or block reference")

    def model_post_init(self, __context):
        if not self.must_contain_element and self.must_contain:
            self.must_contain_element = ", ".join(self.must_contain)
        if not self.source_code_reference and self.code_reference:
            self.source_code_reference = self.code_reference



class A8VivaOutputSchema(BaseModel):
    implementation_mode: str = Field(description="SIMULATION or REAL IMPLEMENTATION")
    backend_name: str = Field(description="Backend used for viva composition")
    total_duration_minutes: int = Field(default=6, description="Target viva duration in minutes")
    total_questions: int = Field(default=8, ge=6, le=12, description="Total questions generated (8 to 10)")

    stage1_recall: List[A8VivaQuestionSchema] = Field(description="Stage 1: 3 recall questions")
    stage2_twist: List[A8VivaQuestionSchema] = Field(description="Stage 2: 3 twist questions")
    stage3_transfer: List[A8VivaQuestionSchema] = Field(description="Stage 3: 2 transfer questions")
    verification_questions: List[A8VivaQuestionSchema] = Field(default_factory=list, description="0-2 verification questions")
    all_questions: List[A8VivaQuestionSchema] = Field(description="All 8-10 viva questions ordered")
    notes: List[str] = Field(default_factory=list)


@AgentRegistry.register
class A8VivaComposerAgent(BaseAgent):
    name = "A8_VivaComposer"
    version = "1.0.0"
    model = "simulation-viva-model"
    prompt_version = "v1.0"
    output_schema = A8VivaOutputSchema
    dependencies = [
        "A1_StandardsAuditor",
        "A2_LogicAuditor",
        "A4_HonestyAuditor",
        "A5_ConceptProber",
        "A6_NoveltyAssessor",
        "A7_CapabilityClassifier",
    ]
    routing_rules = {"tier": 2, "teacher_only": True}

    def get_prompt_text(self, context: AgentContext) -> str:
        from app.prompts.loader import get_agent_system_prompt
        return get_agent_system_prompt("A8")


    def _load_previous(self, context: AgentContext, agent_name: str) -> Dict[str, Any]:
        payload = context.previous_agent_outputs.get(agent_name, {}) if context.previous_agent_outputs else {}
        return payload if isinstance(payload, dict) else {}

    def process(self, context: AgentContext) -> Tuple[str, Dict[str, Any]]:
        a2 = self._load_previous(context, "A2_LogicAuditor")
        a4 = self._load_previous(context, "A4_HonestyAuditor")
        a5 = self._load_previous(context, "A5_ConceptProber")
        a6 = self._load_previous(context, "A6_NoveltyAssessor")
        a7 = self._load_previous(context, "A7_CapabilityClassifier")

        c_sources = context.c_sources or {}
        p1_code = c_sources.get("1") or c_sources.get(1) or ""
        if not p1_code and c_sources:
            p1_code = list(c_sources.values())[0]

        # Extract actual function names from submitted code
        raw_funcs = re.findall(r'\b([a-zA-Z_]\w*)\s*\([^)]*\)\s*\{', p1_code)
        keywords = {"if", "for", "while", "switch", "catch", "else"}
        funcs = [f for f in raw_funcs if f not in keywords]
        if not funcs:
            funcs = ["main"]

        # Extract actual variable names from submitted code
        raw_vars = re.findall(r'\b(?:int|char|float|double|long|short)\s+([a-zA-Z_]\w*)', p1_code)
        vars_list = [v for v in raw_vars if v not in keywords]
        
        main_func = funcs[0]
        helper_func = funcs[1] if len(funcs) > 1 else funcs[0]
        var1 = vars_list[0] if vars_list else "result"
        var2 = vars_list[1] if len(vars_list) > 1 else var1

        line_count = max(1, len(p1_code.splitlines()))
        l_mid = max(1, line_count // 2)

        stage1_questions: List[A8VivaQuestionSchema] = [
            A8VivaQuestionSchema(
                question_id="Q1",
                stage="Stage 1 - Recall",
                question=f"Walk me through the variable initialization and execution flow in function '{main_func}()'.",
                model_answer=f"Function '{main_func}' initializes variables such as '{var1}' and manages the main execution sequence.",
                must_contain=[main_func, "initialization", "execution flow"],
                follow_up=f"Why was variable '{var1}' initialized at this specific point in '{main_func}'?",
                rescue_prompt=f"Look at the first few lines inside function '{main_func}()'.",
                concept="Function Execution & Initialization",
                code_reference=f"Program 1: {main_func}() line 1-{min(10, line_count)}",
            ),
            A8VivaQuestionSchema(
                question_id="Q2",
                stage="Stage 1 - Recall",
                question=f"How does function '{helper_func}()' process input data using variable '{var2}'?",
                model_answer=f"Function '{helper_func}' operates on inputs using '{var2}' to compute intermediate or final results.",
                must_contain=[helper_func, var2, "data processing"],
                follow_up=f"What is the scope and lifetime of variable '{var2}' within '{helper_func}'?",
                rescue_prompt=f"Check line {l_mid} inside '{helper_func}()'.",
                concept="Variable Scope & Function Logic",
                code_reference=f"Program 1: {helper_func}() line {l_mid}",
            ),
            A8VivaQuestionSchema(
                question_id="Q3",
                stage="Stage 1 - Recall",
                question=f"Explain the return statement and function contract of '{main_func}()'.",
                model_answer=f"Function '{main_func}' finishes execution and returns an integer status code to the operating environment.",
                must_contain=[main_func, "return statement", "status code"],
                follow_up="What status code indicates successful termination in C?",
                rescue_prompt=f"Check the return statement at the bottom of '{main_func}()'.",
                concept="Function Return Contracts",
                code_reference=f"Program 1: {main_func}() line {line_count}",
            ),
        ]

        stage2_questions: List[A8VivaQuestionSchema] = [
            A8VivaQuestionSchema(
                question_id="Q4",
                stage="Stage 2 - Twist",
                question=f"In function '{helper_func}()', what would happen if variable '{var1}' was given negative or unexpected values?",
                model_answer=f"If negative values are passed to '{helper_func}', the control flow condition evaluates accordingly, potentially triggering an edge case.",
                must_contain=[helper_func, "negative / boundary values", "edge-case handling"],
                follow_up="How can defensive input validation be added before processing?",
                rescue_prompt="Consider how your conditional checks evaluate negative integer inputs.",
                concept="Edge Case Analysis & Defensive Validation",
                code_reference=f"Program 1: {helper_func}() conditional block",
            ),
            A8VivaQuestionSchema(
                question_id="Q5",
                stage="Stage 2 - Twist",
                question=f"If the loop condition in '{main_func}()' is modified to exit early, how does that affect final output generation?",
                model_answer="Early loop termination reduces iteration count and may bypass processing for remaining input elements.",
                must_contain=[main_func, "early exit", "loop condition"],
                follow_up="What safety check prevents premature exit during processing?",
                rescue_prompt="Think about which iterations would be skipped by an early exit.",
                concept="Control Flow Twist",
                code_reference=f"Program 1: {main_func}() loop boundary",
            ),
            A8VivaQuestionSchema(
                question_id="Q6",
                stage="Stage 2 - Twist",
                question=f"How can variable '{var1}' in '{helper_func}()' be protected against integer arithmetic overflow?",
                model_answer="Promote the data type to a wider integer type (e.g. long or int64_t) or perform pre-addition boundary checks.",
                must_contain=[var1, "arithmetic overflow", "data type promotion"],
                follow_up="What C standard header defines fixed-width integer types like int64_t?",
                rescue_prompt="Recall the data type limits header <limits.h> or <stdint.h>.",
                concept="Data Type Limits & Arithmetic Safety",
                code_reference=f"Program 1: {helper_func}() variable declaration",
            ),
        ]

        stage3_questions: List[A8VivaQuestionSchema] = [
            A8VivaQuestionSchema(
                question_id="Q7",
                stage="Stage 3 - Transfer",
                question=f"How would you generalize function '{helper_func}()' so it can process dynamic data streams of arbitrary size?",
                model_answer=f"Decouple '{helper_func}' from fixed inputs by accepting pointers or dynamic buffer descriptors with explicit length parameters.",
                must_contain=[helper_func, "dynamic buffer", "parameter abstraction"],
                follow_up="Why is passing array length alongside buffer pointers necessary in C?",
                rescue_prompt="Think about how C functions receive array parameters without implicit size information.",
                concept="Algorithm Transfer & Abstraction",
                code_reference=f"Program 1: {helper_func}() signature",
            ),
            A8VivaQuestionSchema(
                question_id="Q8",
                stage="Stage 3 - Transfer",
                question=f"How would you package function '{helper_func}()' into a reusable header file module?",
                model_answer=f"Declare the prototype of '{helper_func}' in a header file with include guards (#ifndef) and implement it in a separate source file.",
                must_contain=[helper_func, "header file", "include guards"],
                follow_up="Why are include guards required in header files?",
                rescue_prompt="Consider what happens when a header file is included multiple times in a single compilation unit.",
                concept="Modular Library Design",
                code_reference=f"Program 1: {helper_func}() prototype",
            ),
        ]

        verification_questions: List[A8VivaQuestionSchema] = []
        if a4.get("review_priority") == "HIGH" or a6.get("novelty_classification") in ["novel", "creative"]:
            verification_questions.append(
                A8VivaQuestionSchema(
                    question_id="Q9",
                    stage="Verification",
                    question=f"Can you explain the exact logic of function '{helper_func}()' step-by-step and write out its control flow on paper?",
                    model_answer=f"Student reproduces the exact control flow and variable manipulation present in '{helper_func}()'.",
                    must_contain=[helper_func, "step-by-step explanation", "authorship verification"],
                    follow_up="Why did you choose this specific logic structure over alternative approaches?",
                    rescue_prompt=f"Start by sketching the input parameters and main loop of '{helper_func}()'.",
                    concept="Authorship & Integrity Verification",
                    code_reference=f"Program 1: {helper_func}() core logic",
                )
            )

        all_questions = stage1_questions + stage2_questions + stage3_questions + verification_questions
        total_questions = len(all_questions)

        notes = [
            "A8 viva questions generated dynamically from submitted C source symbols and upstream findings.",
            f"Extracted functions: {', '.join(funcs)}; Extracted variables: {', '.join(vars_list[:3])}.",
            "Every question contains an evidence reference to the submitted source code.",
        ]

        output_data = A8VivaOutputSchema(
            implementation_mode="DETERMINISTIC",
            backend_name="SimulationVivaComposerBackend",
            total_duration_minutes=6,
            total_questions=total_questions,
            stage1_recall=stage1_questions,
            stage2_twist=stage2_questions,
            stage3_transfer=stage3_questions,
            verification_questions=verification_questions,
            all_questions=all_questions,
            notes=notes,
        ).model_dump()

        raw_response = (
            f"6-Minute Viva Blueprint Generated\n"
            f"Total Questions: {total_questions}\n"
            f"Stage 1 (Recall): {len(stage1_questions)}\n"
            f"Stage 2 (Twist): {len(stage2_questions)}\n"
            f"Stage 3 (Transfer): {len(stage3_questions)}\n"
            f"Verification: {len(verification_questions)}"
        )

        return raw_response, output_data
