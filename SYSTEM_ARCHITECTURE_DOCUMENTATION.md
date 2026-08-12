# System Architecture & Technical Implementation Documentation
## C Lab Automated Evaluation & Viva System

---

## 1. System Overview & Executive Summary

The **C Lab Automated Evaluation & Viva System** is an enterprise-grade AI-powered assessment platform designed for modern computer science curricula. It automates the multi-dimensional evaluation of student C programming lab assignments, PDF lab reports, oral viva exam question generation, classroom diagnostics, and cohort-wide comparative analytics.

### Core Capabilities
- **Multi-Program & Report Submission**: Supports multi-program C source code uploads (`.c`, `.zip`) paired with PDF lab reports.
- **Stage 0 (S0) Deterministic Sandbox**: Runs `gcc` static compilation, AST parsing, style metrics, memory sanitizer checks, and execution test vector sandboxing.
- **11-Agent AI Pipeline (A1–A11)**: Operates a multi-tier dependency graph of specialized LLM evaluation agents.
- **Teacher Review & Fast Examiner Console**: Interactive examiner record drawer, score override workflow, and student release gate.
- **Student Privacy & Appeal Gate**: Privacy-enforced student feedback report console and interactive appeal resolution workflow.
- **Enterprise Telemetry & Security**: SHA-256 prompt version control, Cohen's Kappa ($\kappa$) inter-annotator model calibration, prompt injection defense, multi-model fallback adapters with cost controls, and backfill pipelines.

---

## 2. Technology Stack & Core Tools

| Category | Technology / Library | Purpose & Usage |
| :--- | :--- | :--- |
| **Language & Runtime** | Python 3.14 / FastAPI | Core web framework, asynchronous API routing, and system execution. |
| **ORM & Database** | SQLAlchemy 2.0 / SQLite (dev) / PostgreSQL (prod) | Relational domain modeling, transaction management, and persistence. Database-agnostic via SQLAlchemy abstraction. |
| **Front-End & UI** | Jinja2 Templates / Vanilla CSS & Tailwind | Dark-mode admin consoles, teacher review drawers, student report gates. |
| **Background Jobs** | Celery / Redis Task Pipeline | Asynchronous pipeline execution, background evaluation jobs. |
| **Static Analysis & Sandbox** | GCC Compiler / AST Provider Abstraction | Code compilation, AST structure analysis (Tree-sitter primary, regex fallback), test vector execution sandbox. |
| **AI LLM Routing & Security** | ModelProvider Abstraction Layer | Configurable via `MODEL_PROVIDER`, `TIER1_MODEL`, `TIER2_MODEL`, `OCR_MODEL` environment variables. Supports `MockProvider`, `OllamaProvider`, `vLLMProvider`, `HostedProvider`. |
| **Security & Guardrails** | Prompt Security Service | Instruction override sanitization, XML tags (`<UNTRUSTED_STUDENT_CODE>`), auto-quarantine. |
| **Testing & CI/CD** | Pytest / FastAPI TestClient | Comprehensive automated unit and end-to-end integration testing (104 tests). |

---

## 3. Comprehensive Module Architecture (Modules 0 – 34)

### Phase 1: Core Foundation & Static Infrastructure (Modules 0 – 15)

#### Module 0 — Project Foundation
- Setup FastAPI application shell, Jinja2 template engine, static asset hosting, error handling, health endpoints (`/health`), and test suite foundation.
- **Files**: [main.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/main.py), [settings.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/config/settings.py)

#### Module 1 — Database Models & Schema
- Engineered relational database schema:
  - `User`, `Student`, `Teacher`, `Coordinator`
  - `ClassGroup`, `LabRound`, `ProblemPack`, `ProblemPackVersion`
  - `Submission`, `ProgramSubmission`, `ReportPage`
  - `StaticAnalysis`, `AgentRun`, `AgentOutput`
  - `TeacherOverride`, `ExaminerRecord`, `VivaSession`, `Appeal`
  - `ModelVersion`, `PromptVersion`, `CalibrationRun`
- **Files**: [domain.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/models/domain.py), [session.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/database/session.py)

#### Module 2 — Auth, RBAC & User Management
- Session cookie authentication, password hashing (`passlib`), role-based access control (`UserRole.STUDENT`, `UserRole.TEACHER`, `UserRole.COORDINATOR`, `UserRole.ADMIN`).
- **Files**: [auth.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/auth.py)

#### Module 3 — Problem Pack Management
- Problem pack versioning, JSON payload validation (programs, canonical solutions, rubrics, test vectors), version tagging, active pack freezing.
- **Files**: [problem_pack_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/problem_pack_service.py)

#### Module 4 — Student Submission Pipeline
- Upload handler supporting single `.c` files, multi-program `.zip` archives, and PDF lab report extraction.
- **Files**: [submission_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/submission_service.py)

#### Module 5 — Stage 0 (S0) Static Analysis & Execution Sandbox
- `S0AnalysisEngine`: GCC static compilation, AST metric extraction (cyclomatic complexity, nesting depth), token-level Jaccard code similarity, memory sanitizer checks (`ASan`, `UBSan`), and test vector sandbox execution.
- Uses `ASTProvider` abstraction (`TreeSitterASTProvider` primary, `FallbackRegexASTProvider` fallback). S0 is purely deterministic — **never depends on an LLM**.
- **Files**: [s0_analysis_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/s0_analysis_service.py), [sandbox_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/sandbox_service.py)

#### Module 6 — Agent Framework & Base Agent Abstraction
- `BaseAgent` abstract class with prompt hashing (`SHA-256`), output schema validation (`Pydantic`), structured error collection, and automatic quarantine on validation failure.
- `AgentContext` data class providing submission context to all agents.
- `AgentResult` data class with full execution telemetry: `agent_name`, `agent_version`, `model`, `prompt_version`, `prompt_hash`, `input_hash`, `output_hash`, `execution_time_ms`, `structured_data`, `schema_valid`, `errors`, `quarantined`.
- **Files**: [base.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/base.py), [context.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/context.py), [result.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/result.py)

#### Module 7 — Model Provider Abstraction Layer
- `ModelProvider` abstract base class with `generate()` contract.
- Concrete implementations: `MockProvider`, `OllamaProvider`, `vLLMProvider`, `HostedProvider`.
- Configuration-driven via environment variables: `MODEL_PROVIDER`, `TIER1_MODEL`, `TIER2_MODEL`, `OCR_MODEL`.
- Factory method `MultiModelProviderAdapter.get_provider()` routes to the correct provider based on configuration.
- System works completely with `MockProvider` first — production model names are **not** hard-coded.
- **Files**: [llm_provider_adapter.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/llm_provider_adapter.py)

#### Module 8 — A1 Standards Auditor Agent
- `A1StandardsAuditor`: Evaluates adherence to C coding standards (naming conventions, formatting, documentation, header guards, proper use of standard library functions).
- Pydantic output schema validation with auto-quarantine on failure.
- **Files**: [a1_standards_auditor.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a1_standards_auditor.py), [a1_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/a1_service.py)

#### Module 9 — A2 Logic Examiner Agent
- `A2LogicAuditor`: Inspects program logic, control flow correctness, edge case handling, algorithm correctness, and semantic logic issues.
- **Files**: [a2_logic_auditor.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a2_logic_auditor.py), [a2_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/a2_service.py)

#### Module 10 — A3 OCR Transcriber & Report Auditor Agent
- `A3ReportAuditor`: Transcribes and audits PDF lab reports. Assesses report quality, methodology descriptions, output documentation, and conclusion completeness.
- OCR subsystem in [a3_ocr.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/a3_ocr.py) supports configurable OCR model via `OCR_MODEL` environment variable.
- **Files**: [a3_report_auditor.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a3_report_auditor.py), [a3_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/a3_service.py), [a3_ocr.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/a3_ocr.py)

#### Module 11 — A4 Honesty & Consistency Auditor Agent
- `A4HonestyAuditor`: Detects plagiarism indicators, AI-generated code signatures, copy-paste evidence, and report-code consistency gaps.
- **Teacher-only output**: A4 results are **never** exposed to students. Hidden from student report context.
- **Files**: [a4_honesty_auditor.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a4_honesty_auditor.py), [a4_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/a4_service.py)

#### Module 12 — A5 Concept Prober Agent
- `A5ConceptProber`: Probes depth of understanding for C programming concepts referenced in the submission (pointers, memory management, data structures, I/O, etc.).
- **Files**: [a5_concept_prober.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a5_concept_prober.py), [a5_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/a5_service.py)

#### Module 13 — A6 Novelty Assessor Agent
- `A6NoveltyAssessor`: Assesses whether the student's solution demonstrates original problem-solving approaches, creative algorithm choices, or novel techniques beyond template solutions.
- Classification: `standard` | `creative` | `novel`. Novel classifications require human confirmation.
- **Files**: [a6_novelty_assessor.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a6_novelty_assessor.py), [a6_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/a6_service.py)

#### Module 14 — Model Routing, Escalation & Output Schema Validation
- `AgentRouter`: Routes agent execution to appropriate model tiers based on task complexity and routing rules.
- `AgentRegistry`: Central registry for agent discovery and instantiation.
- Output schema validation via Pydantic `model_validate()` with structured error collection.
- Quarantine/retry handling: Failed schema validation auto-quarantines the result for human review.
- **Files**: [router.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/router.py), [registry.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/registry.py)

#### Module 15 — Agent Execution Contracts & Versioning
- Every `AgentResult` records: `agent_version`, `model`, `prompt_version`, `prompt_hash`, `input_hash`, `output_hash`, `execution_time_ms`, `timestamp`.
- Grading rounds are reproducible via hash-based determinism contracts.
- Problem Pack version tracked per evaluation via `ProblemPackVersion` model.
- **Files**: [result.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/result.py), [base.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/base.py)

---

### Phase 2: Tier-2 AI Agents & Synthesis (Modules 16 – 21)

#### Module 16 — A7 Capability Classifier Agent
- `A7CapabilityClassifier`: Evaluates overall student programming competency and assigns capability bands (`Basic`, `Intermediate`, `Pro`) with confidence scoring.
- Pro band classifications require `human_confirmation_required = True`.
- **Files**: [a7_capability_classifier.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a7_capability_classifier.py), [a7_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/a7_service.py)

#### Module 17 — A8 Viva Composer Agent
- `A8VivaComposer`: Generates a structured **6-minute viva** with **8–10 questions** across three stages:
  - **Stage 1 — Recall**: 3 questions testing factual code knowledge
  - **Stage 2 — Twist**: 3 questions testing edge-case reasoning and modifications
  - **Stage 3 — Transfer**: 2 questions testing concept transfer to new contexts
  - **Verification** (Optional): 0–2 additional questions for consistency checks
- Every question includes: `question`, `model_answer`, `must_contain_element`, `follow_up`, `rescue_prompt`, `concept`, `source_code_reference`.
- **Files**: [a8_viva_composer.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a8_viva_composer.py), [a8_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/a8_service.py)

#### Module 18 — Examiner Record & Fast Teacher Console UI
- Built [examiner_record.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/teacher/examiner_record.html) with examiner scoring drawer, viva response recording, and immediate score submission.
- **Files**: [examiner_record_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/examiner_record_service.py)

#### Module 19 — A9 Student Report Agent
- `A9StudentReport`: Synthesizes evaluation outputs into a constructive student feedback report with **exactly 3 targeted improvements** and line-referenced refactoring instructions.
- **Privacy Filter**: Strips `honesty`, `similarity`, `capability_band`, `review_priority`, AI indicators, and teacher-only evidence before rendering.
- **Files**: [a9_student_report.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a9_student_report.py), [a9_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/a9_service.py)

#### Module 20 — A10 Classroom Diagnostician Agent
- `A10ClassroomDiagnostician`: Aggregates class-level concept heatmaps, pitfall distributions, weak concept rosters, and at-risk student lists. Strictly **does NOT rank teachers**.
- **Files**: [a10_classroom_diagnostician.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a10_classroom_diagnostician.py), [a10_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/a10_service.py)

#### Module 21 — A11 Cross-Class Comparator Agent
- `A11CrossClassComparator`: Aggregates cohort-wide multi-class diagnostics, problem design anomaly detection, and **exactly 3 coordinator actions**. Strictly **never ranks teachers**.
- **Files**: [a11_cross_class_comparator.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a11_cross_class_comparator.py), [a11_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/a11_service.py)

---

### Phase 3: Pipeline Orchestration & Asynchronous Jobs (Modules 22 – 23)

#### Module 22 — Evaluation Orchestration Pipeline
- `EvaluationOrchestrator`: Implements the full dependency graph:
  $$\text{S0} \rightarrow \text{A1+A2+A3+A5} \rightarrow \text{A4+A6} \rightarrow \text{A7} \rightarrow \text{A8+A9} \rightarrow \text{A10+A11} \rightarrow \text{Teacher Gate}$$
  Guarantees idempotency, resumability, and state transition tracking (`QUEUED`, `PROCESSING`, `HUMAN_REVIEW`, `COMPLETED`).
- **Files**: [evaluation_orchestrator.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/evaluation_orchestrator.py)

#### Module 23 — Celery / Asynchronous Background Queue
- Async background task queues for offloading evaluation pipeline processing without blocking HTTP request threads.
- **Files**: [evaluation_tasks.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/tasks/evaluation_tasks.py)

---

### Phase 4: Teacher & Student Workflows (Modules 24 – 29)

#### Module 24 — Teacher Review Console
- [review.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/teacher/review.html): Multi-program code viewer, PDF report viewer, agent score drawers, and human override form (`process_teacher_review_action`).
- **Files**: [review_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/review_service.py)

#### Module 25 — Student Report Console & Release Gate
- [report.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/student/report.html): Renders pending release gate notice (`released == False`) or full feedback report (`released == True`).
- **Privacy Engine**: Strips internal fields (`honesty`, `similarity`, `capability_band`, `review_priority`, `AI indicators`, `teacher-only evidence`) before rendering to students.

#### Module 26 — Classroom Diagnostician UI (A10 View)
- [class_diagnostics.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/teacher/class_diagnostics.html): Interactive class concept heatmaps, completeness metrics, pitfall lists, at-risk rosters, and intervention recommendations.

#### Module 27 — Cross-Class Comparator UI (A11 View)
- [cohort_diagnostics.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/coordinator/cohort_diagnostics.html): Cohort health, local vs global concept split, poorly-designed problem flags, and **exactly 3 coordinator actions**.

#### Module 28 — Audit Trail & Log Explorer
- [audit_log.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/admin/audit_log.html): Admin telemetry explorer filtering agent execution logs, token usage, estimated USD costs, and interactive override diff drawers.
- **Files**: [audit_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/audit_service.py)

#### Module 29 — Student Appeal Workflow
- [appeals_list.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/teacher/appeals_list.html): Student grade appeal submission, teacher appeal management queue, and resolution modal.

---

### Phase 5: Security, Fallbacks & System Integration (Modules 30 – 34)

#### Module 30 — Prompt Security & Anti-Prompt-Injection System
- `PromptSecurityService`: Hardened security system headers, instruction override detection (`"Ignore previous instructions"`, `"DAN Mode"`), XML encapsulation (`<UNTRUSTED_STUDENT_CODE>`), and auto-quarantine.
- **Files**: [prompt_security.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/prompt_security.py)

#### Module 31 — Multi-Model Provider Fallback Adapter & Cost Control
- `MultiModelProviderAdapter`: Implements configurable provider fallback hierarchy with token usage tracking and USD cost controls per run/student/class with lab round budget caps.
- Provider selection is configuration-driven — exact production models are selected via `TIER1_MODEL`, `TIER2_MODEL`, `OCR_MODEL` environment variables.
- **Files**: [llm_provider_adapter.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/llm_provider_adapter.py)

#### Module 32 — Agent Versioning, Prompt Registry & Model Calibration
- [prompts.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/admin/prompts.html): Prompt registry with SHA-256 version control and Cohen's Kappa ($\kappa$) inter-annotator agreement calibration math:
  $$\kappa = \frac{P_o - P_e}{1 - P_e}$$
- **Files**: [prompt_registry_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/prompt_registry_service.py)

#### Module 33 — Batch Re-Evaluation & Historical Backfill Pipeline
- [batch_jobs.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/admin/batch_jobs.html): Backfill engine supporting historical re-evaluations with version tagging and **strict preservation of teacher human overrides**.
- **Files**: [batch_reevaluation_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/batch_reevaluation_service.py)

#### Module 34 — Complete System Integration & End-to-End Test Suite
- [test_full_system_e2e_integration.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_full_system_e2e_integration.py): Master integration test suite validating the complete pipeline flow across all 35 modules.

---

## 4. Evaluation Dependency Graph

```
S0 (Deterministic Static Analysis)
 ↓
A1 + A2 + A3 + A5 (Tier-1 Parallel Audits)
 ↓
A4 + A6 (Honesty & Novelty Audits)
 ↓
A7 (Capability Classifier)
 ↓
A8 + A9 (Viva Composer & Student Report)
 ↓
A10 (Classroom Diagnostician)
 ↓
A11 (Cross-Class Comparator)
 ↓
Teacher Gate (Human Review / Auto-Complete)
```

---

## 5. Security, Privacy & Control Rules

1. **Strict Privacy Filtering**: Internal evaluation metrics (`honesty`, `similarity`, `capability_band`, `review_priority`, `AI indicators`, `teacher-only evidence`) are strictly purged from student contexts.
2. **Anti-Prompt-Injection Defense**: Student code and report text are enclosed in `<UNTRUSTED_STUDENT_CODE>` tags with hard system security headers.
3. **Teacher Override Preservation**: Human teacher manual overrides (`TeacherOverride`) are strictly preserved and never overwritten by automated batch re-evaluations.
4. **No Teacher Ranking Constraint**: Classroom (A10) and Cohort (A11) diagnostics are strictly prohibited from ranking individual teachers.
5. **Student Appeal Workflow**: Students may submit grade appeals; teachers review and resolve via the appeal management queue.

---

## 6. Model Provider Architecture

```
ModelProvider (ABC)
├── MockProvider      ← Default for development & testing
├── OllamaProvider    ← Local self-hosted models
├── vLLMProvider      ← High-throughput local inference
└── HostedProvider    ← Cloud API providers

Configuration:
  MODEL_PROVIDER = mock | ollama | vllm | hosted
  TIER1_MODEL    = (configurable at deployment)
  TIER2_MODEL    = (configurable at deployment)
  OCR_MODEL      = (configurable at deployment)
```

---

## 7. AST Provider Architecture

```
ASTProvider (ABC)
├── TreeSitterASTProvider       ← Primary (production C parser)
└── FallbackRegexASTProvider    ← Fallback (structural tokenization)

S0 Analysis is purely deterministic — never depends on an LLM.
```

---

## 8. Agent Execution Telemetry & Versioning

Every agent execution records:
- `agent_name`, `agent_version`
- `model` (LLM model used)
- `prompt_version`, `prompt_hash` (SHA-256)
- `input_hash`, `output_hash` (SHA-256)
- `execution_time_ms`, `timestamp`
- `schema_valid`, `errors`, `quarantined`

Grading rounds are fully reproducible via hash-based determinism contracts.

---

## 9. Database Architecture

| Environment | Database | Notes |
| :--- | :--- | :--- |
| **Development** | SQLite | Zero-config local development |
| **Production** | PostgreSQL | Scalable, concurrent, ACID-compliant |

SQLAlchemy 2.0 serves as the database-agnostic abstraction layer. Connection configuration is driven by the `DATABASE_URL` environment variable.

---

## 10. Verification & Test Results

```text
======================= 104 passed, 1 warning in 14.63s =======================
```

All **104 automated unit and integration tests** pass cleanly across 36 test files covering:
- All 11 AI agents (A1–A11)
- Agent framework, schema validation, and quarantine handling
- Evaluation orchestration pipeline (dependency graph, idempotency, resumability)
- Teacher review console (9 action types)
- Student report console (release gate, privacy filtering, RBAC)
- Classroom and cohort diagnostics (no-teacher-ranking enforcement)
- Prompt security (injection detection, XML wrapping, auto-quarantine)
- Multi-model fallback (primary success, failover hierarchy)
- Prompt registry and model calibration
- Batch re-evaluation (teacher override preservation)
- Full end-to-end integration lifecycle

---

### Key File Map Reference

| Module | Core Code File | UI Template | Test File |
| :--- | :--- | :--- | :--- |
| **S0 Analysis** | [s0_analysis_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/s0_analysis_service.py) | - | [test_s0_analysis.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_s0_analysis.py) |
| **Agent Framework** | [base.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/base.py), [result.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/result.py) | - | [test_agent_framework.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_agent_framework.py) |
| **Model Provider** | [llm_provider_adapter.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/llm_provider_adapter.py) | - | [test_providers.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_providers.py) |
| **A1 Standards** | [a1_standards_auditor.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a1_standards_auditor.py) | - | [test_a1_standards_auditor.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_a1_standards_auditor.py) |
| **A2 Logic** | [a2_logic_auditor.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a2_logic_auditor.py) | - | [test_a2_logic_auditor.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_a2_logic_auditor.py) |
| **A3 Report/OCR** | [a3_report_auditor.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a3_report_auditor.py), [a3_ocr.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/a3_ocr.py) | - | [test_a3_report_auditor.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_a3_report_auditor.py) |
| **A4 Honesty** | [a4_honesty_auditor.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a4_honesty_auditor.py) | - | [test_a4_honesty_auditor.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_a4_honesty_auditor.py) |
| **A5 Concept** | [a5_concept_prober.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a5_concept_prober.py) | - | [test_a5_concept_prober.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_a5_concept_prober.py) |
| **A6 Novelty** | [a6_novelty_assessor.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a6_novelty_assessor.py) | - | [test_a6_novelty_assessor.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_a6_novelty_assessor.py) |
| **A7 Capability** | [a7_capability_classifier.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a7_capability_classifier.py) | - | [test_a7_capability_classifier.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_a7_capability_classifier.py) |
| **A8 Viva** | [a8_viva_composer.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a8_viva_composer.py) | [examiner_record.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/teacher/examiner_record.html) | [test_a8_viva_composer.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_a8_viva_composer.py) |
| **A9 Report** | [a9_student_report.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a9_student_report.py) | [report.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/student/report.html) | [test_a9_student_report.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_a9_student_report.py) |
| **A10 Classroom** | [a10_classroom_diagnostician.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a10_classroom_diagnostician.py) | [class_diagnostics.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/teacher/class_diagnostics.html) | [test_a10_classroom_diagnostician.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_a10_classroom_diagnostician.py) |
| **A11 Cohort** | [a11_cross_class_comparator.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/agents/a11_cross_class_comparator.py) | [cohort_diagnostics.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/coordinator/cohort_diagnostics.html) | [test_a11_cross_class_comparator.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_a11_cross_class_comparator.py) |
| **Orchestration** | [evaluation_orchestrator.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/evaluation_orchestrator.py) | - | [test_evaluation_orchestration.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_evaluation_orchestration.py) |
| **Teacher Review** | [review_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/review_service.py) | [review.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/teacher/review.html) | [test_teacher_review_console.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_teacher_review_console.py) |
| **Student Report** | [a9_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/a9_service.py) | [report.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/student/report.html) | [test_student_report_console.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_student_report_console.py) |
| **Prompt Security** | [prompt_security.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/prompt_security.py) | - | [test_prompt_security.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_prompt_security.py) |
| **Multi-Model Adapter** | [llm_provider_adapter.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/llm_provider_adapter.py) | - | [test_multi_model_fallback.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_multi_model_fallback.py) |
| **Prompt Registry** | [prompt_registry_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/prompt_registry_service.py) | [prompts.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/admin/prompts.html) | [test_prompt_registry_calibration.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_prompt_registry_calibration.py) |
| **Batch Re-Eval** | [batch_reevaluation_service.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/services/batch_reevaluation_service.py) | [batch_jobs.html](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/templates/admin/batch_jobs.html) | [test_batch_reevaluation.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_batch_reevaluation.py) |
| **Full E2E** | [main.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/app/main.py) | All Consoles | [test_full_system_e2e_integration.py](file:///c:/Users/kampa/OneDrive/Desktop/New%20Project/tests/test_full_system_e2e_integration.py) |
