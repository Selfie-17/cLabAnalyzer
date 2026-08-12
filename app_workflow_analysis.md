# 🔍 Complete Real User Workflow & Architecture Analysis

> [!IMPORTANT]
> **Source Code Audit Notice**: This analysis was conducted strictly by inspecting the actual models, routes, services, agents, database schemas, Jinja templates, and orchestration files. **No source code was modified, no database tables were mutated, and no seed scripts were executed.**

---

## 1. User Role Analysis

Based on route decorators (`require_roles(...)`), models (`UserRole`), and database profiles (`Student`, `Teacher`, `Coordinator`), the application defines four distinct user roles:

### 🛠️ ADMIN (`UserRole.ADMIN`)
- **Authentication**: Logs in at `/login` with credentials (e.g., `admin@univ.edu` / `password123`) or via `/register`.
- **Primary Route Prefix**: `/admin` and `/test`.
- **Capabilities Verified from Code**:
  1. **User Visibility** (`GET /admin/users`): Views table of registered `User` records. *Note: The UI template `admin/users.html` is a read-only list view; there is no POST endpoint to create or edit users within `/admin/users`.*
  2. **Role Mapping Inspector** (`GET /admin/roles`): Read-only permission breakdown view.
  3. **System & Storage Diagnostics**: Checks database connection and Gemini API status (`GET /admin/system-health`), model/environment settings (`GET /admin/configuration`), database counts (`GET /admin/storage`), and AI provider status (`GET /admin/ai-provider`).
  4. **Prompt Registry** (`GET /admin/prompts`): Views active prompt templates (`PromptVersion`).
  5. **Audit Logs** (`GET /admin/audit-logs`): Filters system-wide `AuditRecord` logs.
  6. **Pipeline Test Console** (`GET /test`, `POST /test/run`): Triggers end-to-end background pipeline runs on uploaded `.c` files and `.pdf` reports.
- **Admin Setup Requirements**: Admin does **not** configure Gemini API keys via web UI (key is loaded from `.env`). Admin does **not** need to create classes or problem packs for the core pipeline.

---

### 👨‍🏫 TEACHER (`UserRole.TEACHER`)
- **Authentication**: Logs in at `/login` (`teacher@univ.edu` / `password123`) or registers via `/register` with `role=TEACHER`. Linked to a `Teacher` profile (`department`, `designation`).
- **Primary Route Prefix**: `/teacher` and `/viva`.
- **Verified Code Workflow Answers**:
  1. **Task / Problem Pack Terminology**: The codebase calls it a **Problem Pack** (model: `ProblemPack`, table: `problem_packs`). In UI navigation, it is labeled **"Problem Packs"** (`/teacher/problem-packs`).
  2. **Creation Workflow**:
     - Teacher navigates to `/teacher/problem-packs/create`.
     - Submits POST `/teacher/problem-packs` with `code` (e.g. `PP-01`) and `title`.
     - `create_problem_pack(...)` creates a `ProblemPack` record in `DRAFT` status and automatically attaches an initial `ProblemPackVersion` (version 1) containing standard P0 payload JSON.
  3. **P0 Generation**: `create_problem_pack` populates version 1 payload containing canonical solution code, AST complexity baselines, concept tags, pitfalls, fundamental probes, viva bank, and test vectors (`input: "10\n", expected_output: "Index: 3"`).
  4. **Editing & Versioning**: Teacher can edit title and payload JSON at `GET/POST /teacher/problem-packs/{pack_id}/edit`. Submitting updates creates a new `ProblemPackVersion` (version 2, 3, etc.) and updates `current_version_id`.
  5. **Freeze / Publish**: On `/teacher/problem-packs/{pack_id}`, Teacher clicks "Freeze / Publish". Submitting POST `/teacher/problem-packs/{pack_id}/state` with `target_state=FROZEN` transitions state to `FROZEN`. Frozen packs **cannot** be edited.
  6. **How Task Becomes Available to Students**:
     - Database schema requires a `LabRound` (`lab_rounds` table) referencing `class_id` and `problem_pack_id` with `status="ACTIVE"`.
  7. **Evaluation Triggering & Review**:
     - Submissions appear in Teacher's Review Queue (`GET /teacher/review`) and Submissions List (`GET /teacher/submissions`).
     - Opening `/student/submissions/{submission_id}` or `/teacher/review/{submission_id}` displays all evaluation stages (S0, A1–A11). Missing evaluation stages automatically trigger on-demand upon page load if not already evaluated.
  8. **Accept / Override**:
     - On `/teacher/review/{submission_id}`, Teacher can accept or submit an override form (POST `/teacher/review/{submission_id}/override`). This creates a `TeacherOverride` DB record capturing `target_field`, `original_value`, `override_value`, and `reason`.
  9. **Where Teacher Views Each Stage**:
     - **S0, A1, A2, A3, A4, A5, A6**: `/student/submissions/{submission_id}` or `/teacher/review/{submission_id}`.
     - **A7 (Capability Band), A8 (Viva), A9 (Student Report)**: Submission Detail page & `/viva/examiner/{submission_id}`.
     - **A10 (Class Diagnostics)**: `/teacher/class-diagnostics`.
     - **A11 (Cohort Diagnostics)**: Accessible via `/coordinator/cohort-diagnostics`.

---

## 2. Student Workflow

The actual student interaction sequence supported by the code:

```text
1. Login at /login (or Register at /register with role=STUDENT)
   ↓
2. Redirected to Student Dashboard (/student/dashboard)
   ↓
3. Click "Submit Lab" in sidebar (/student/upload)
   ↓
4. Select active Lab Round from <select name="lab_round_id"> dropdown
   ↓
5. Select C Source File (.c) for program_1
   ↓
6. (Optional) Select Handwritten Report PDF (.pdf) for report_page_1
   ↓
7. Click "Submit Work" (POST /student/submissions/new)
   ↓
8. Redirected to Submission Detail page (/student/submissions/{submission_id})
   ↓
9. Synchronous S0 Analysis & on-demand Tier-1 Audits (A1, A2, A3) execute
   ↓
10. View overall score, compiler results, style audit, logic audit, VLM report analysis, and generated Viva questions
```

### Verified Code Details:
- **Task Discovery**: `/student/upload` queries `LabRound.filter_by(status="ACTIVE").all()`.
- **Required Files & Formats**: At least one `.c` source file is required (`program_1`). Report `.pdf` is optional (`report_page_1`).
- **Immediate Post-Submission Actions**:
  - `submission_service.validate_and_process_submission(...)` saves `.c` files to disk (`uploads/submissions/{sub_id}/`).
  - Instantly executes GCC compilation and C-AST static analysis (`s0_analysis_service.run_s0_program_analysis`).
  - Creates `Submission`, `ProgramSubmission`, `StaticAnalysis`, and `ReportPage` records.
- **Evaluation Visibility**:
  - Student views `/student/submissions/{submission_id}` with tabs for Overview, Static Analysis (S0), Code Quality (A1), Logic & Complexity (A2), and Report Analysis (A3).
  - Teacher-only audits (A4 Honesty/Plagiarism, A5 Concept Prober, A6 Novelty) are **hidden** from Student view (`show_teacher_audits=False`).
- **Resubmission & Limits**: Students can submit multiple times; each submission creates a separate `Submission` record.

---

## 3. Evaluation Workflow Backend Trace

```text
POST /student/submissions/new
   │
   ├──> submission_service.validate_and_process_submission()
   │      ├── Save C files & PDF images to uploads/submissions/{sub_id}/
   │      ├── DB: Create Submission (status=QUEUED)
   │      ├── DB: Create ProgramSubmission records
   │      ├── DB: Create ReportPage records
   │      └── s0_analysis_service.run_s0_program_analysis() [Synchronous]
   │             ├── Run GCC compiler via subprocess in sandbox
   │             ├── Extract C AST metrics (cyclomatic complexity, nesting depth)
   │             └── DB: Create StaticAnalysis record
   │
   └──> Redirect to GET /student/submissions/{submission_id}
          │
          └── On Page Load: evaluation_orchestrator or on-demand service execution:
                 ├── run_a1_standards_audit()  ──> DB: AgentRun & AgentOutput (A1_StandardsAuditor)
                 ├── run_a2_logic_audit()      ──> DB: AgentRun & AgentOutput (A2_LogicAuditor)
                 ├── run_a3_report_audit()     ──> DB: AgentRun & AgentOutput (A3_ReportAuditor)
                 ├── (If Teacher View) run_a4_honesty_audit()   ──> DB: AgentRun & AgentOutput (A4)
                 ├── (If Teacher View) run_a5_concept_prober()  ──> DB: AgentRun & AgentOutput (A5)
                 ├── (If Teacher View) run_a6_novelty_assessor()──> DB: AgentRun & AgentOutput (A6)
                 ├── run_a7_capability_classifier() ──> DB: AgentRun & AgentOutput (A7) & StudentAggregate
                 ├── run_a8_viva_composer()         ──> DB: AgentRun & AgentOutput (A8) & VivaSession
                 ├── run_a9_student_report()        ──> DB: AgentRun & AgentOutput (A9)
                 ├── run_a10_classroom_diagnostician() ──> DB: ClassAnalytics
                 └── run_a11_cross_class_comparator()  ──> DB: CohortAnalytics
```

---

## 4. S0 → AI Agent Dependency Graph & Stage Matrix

```mermaid
graph TD
    INPUT[Student Input: .c + .pdf] --> S0[S0: Deterministic GCC & AST]
    S0 --> A1[A1: Standards Auditor]
    S0 --> A2[A2: Logic & Complexity Auditor]
    INPUT --> A3[A3: Handwritten VLM Report Auditor]
    
    A1 & A2 & A3 --> A4[A4: Honesty & Plagiarism Auditor]
    A1 & A2 & A3 --> A5[A5: Concept & Misconception Prober]
    
    S0 & A2 --> A6[A6: Solution Novelty Assessor]
    
    A1 & A2 & A3 & A4 & A5 & A6 --> A7[A7: Capability Classifier]
    
    A7 --> A8[A8: Viva Exam Composer]
    A7 --> A9[A9: Student Report Generator]
    
    A7 & A8 --> A10[A10: Classroom Diagnostician]
    A10 --> A11[A11: Cross-Class Cohort Comparator]
```

### Stage Execution Matrix

| Stage | Triggered By | Inputs Consumed | Output Produced | Stored In Model | Consumed By |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **S0** | Submission creation | `.c` source code | GCC stdout/stderr, compilation status, AST depth, cyclomatic complexity | `StaticAnalysis` | A1, A2, A4, A6, A7, A9 |
| **P0** | Problem Pack creation | Problem spec parameters | Canonical C code, baselines, test vectors | `ProblemPackVersion` | A1, A2, A6, S0 |
| **A1** | Detail page view / Pipeline | Source code + S0 metrics | Style score, safety score, maintainability rating | `AgentRun`, `AgentOutput` | A4, A5, A7, A9 |
| **A2** | Detail page view / Pipeline | Source code + S0 metrics | Logic score, algorithm correctness, time/space complexity | `AgentRun`, `AgentOutput` | A4, A5, A6, A7, A9 |
| **A3** | Detail page view / Pipeline | Report `.pdf` / images | Handwritten VLM transcription, aim/algorithm extraction, confidence score | `AgentRun`, `AgentOutput` | A4, A5, A7, A9 |
| **A4** | Teacher review / Pipeline | A1, A2, A3 outputs | Alignment rating, divergence flags, review priority (`HIGH`/`LOW`) | `AgentRun`, `AgentOutput` | A7, Teacher Gate |
| **A5** | Teacher review / Pipeline | A1, A2, A3 outputs | Identified misconceptions, targeted probe questions | `AgentRun`, `AgentOutput` | A7, A8 |
| **A6** | Teacher review / Pipeline | Source code + P0 baseline | Novelty classification (`standard`/`novel`), structural originality score | `AgentRun`, `AgentOutput` | A7, Teacher Gate |
| **A7** | Pipeline / Orchestrator | A1–A6 outputs | Capability Band (`BASIC`, `INTERMEDIATE`, `PRO`), composite score | `AgentRun`, `AgentOutput`, `StudentAggregate` | A8, A9, A10, Gate |
| **A8** | Pipeline / Orchestrator | A5, A7 outputs + C symbols | Customized viva question bank referencing exact code symbols | `AgentRun`, `AgentOutput`, `VivaSession` | Examiner Console |
| **A9** | Pipeline / Orchestrator | A1, A2, A3, A7 outputs | Student-facing narrative feedback report | `AgentRun`, `AgentOutput` | Student Detail View |
| **A10**| Pipeline / Orchestrator | Class student aggregates | Concept health distribution, at-risk student list | `ClassAnalytics` | Teacher Class Diagnostics |
| **A11**| Pipeline / Orchestrator | Cohort class analytics | Cross-class comparative metrics, cohort-wide anomalies | `CohortAnalytics` | Coordinator Cohort Hub |

---

## 5. Database Lifecycle & Schema Sequence

Starting from an initial deployment:

```text
1. User (email, password_hash, role)
   ├── Student (user_id, roll_number, section, batch_year)
   ├── Teacher (user_id, department, designation)
   └── Coordinator (user_id, department)
        ↓
2. ClassGroup (name, code, teacher_id, academic_term)
        ↓
3. ProblemPack (title, code, created_by_id, status)
   └── ProblemPackVersion (problem_pack_id, version_number, payload_json)
        ↓
4. LabRound (class_id, title, problem_pack_id, start_time, end_time, status)
        ↓
5. Submission (student_id, lab_round_id, submitted_at, status)
   ├── ProgramSubmission (submission_id, program_number, source_code, filename)
   │     └── StaticAnalysis (program_submission_id, static_json, compilation_status, score)
   ├── ReportPage (submission_id, page_number, image_path, mapped_program_number)
   ├── AgentRun (submission_id, agent_name, status)
   │     └── AgentOutput (agent_run_id, output_json, schema_valid)
   ├── VivaSession (submission_id, status, questions_json, score)
   │     └── ExaminerRecord (viva_session_id, teacher_id, stage_evaluations_json, notes)
   ├── TeacherOverride (submission_id, teacher_id, target_field, override_value, reason)
   ├── Appeal (submission_id, student_id, reason, status)
   └── InjectionAttempt (submission_id, detected_text, threat_level, status)
```

---

## 6. Page / Route Map

### 👨‍🎓 Student Route Map
| Page Name | URL Path | Role | Purpose | Previous Step | Next Step |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Login | `/login` | Public | Authenticate student | — | Student Dashboard |
| Register | `/register` | Public | Create student account | — | Login / Dashboard |
| Dashboard | `/student/dashboard` | Student | View stats & recent submissions | Login | Upload Lab / Submissions |
| My Submissions | `/student/submissions` | Student | List past lab submissions | Dashboard | View Submission Detail |
| Submit Lab | `/student/upload` | Student | Upload `.c` program & PDF report | Dashboard | Submission Detail |
| Submission Detail | `/student/submissions/{id}` | Student | View evaluation tabs (S0, A1, A2, A3) | Submit Lab / List | Profile / Dashboard |
| Profile | `/student/profile` | Student | View profile details | Dashboard | Logout |

### 👨‍🏫 Teacher Route Map
| Page Name | URL Path | Role | Purpose | Previous Step | Next Step |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Dashboard | `/teacher/dashboard` | Teacher | Overview of classes & reviews | Login | Problem Packs / Submissions |
| Problem Packs List | `/teacher/problem-packs` | Teacher | Manage & view Problem Packs | Dashboard | Create / Edit Pack |
| Create Problem Pack | `/teacher/problem-packs/create`| Teacher | Form to add new Problem Pack | List | Edit Payload / Detail |
| Edit Problem Pack | `/teacher/problem-packs/{id}/edit`| Teacher | Edit payload JSON & versioning | Detail | Freeze / Publish |
| Problem Pack Detail | `/teacher/problem-packs/{id}` | Teacher | View versions, status, freeze pack | Edit / List | Compare / Freeze |
| Student Submissions| `/teacher/submissions` | Teacher | Browse all student submissions | Dashboard | Submission Detail |
| Review Queue | `/teacher/review` | Teacher | Submissions needing human review | Dashboard | Review Detail |
| Review Detail | `/teacher/review/{id}` | Teacher | Full A1–A11 audit view & override | Review Queue | Submit Override |
| Class Diagnostics | `/teacher/class-diagnostics` | Teacher | Concept health & class metrics | Dashboard | Reports |

---

## 7. "Clean Database" Scenario Simulation

Here is what occurs step-by-step when starting with a clean database provisioned **only** with user accounts (`student@univ.edu`, `teacher@univ.edu`, `coordinator@univ.edu`, `admin@univ.edu`):

1. **Admin Logs In**:
   - Opens `http://127.0.0.1:8000/login`, enters `admin@univ.edu` / `password123`.
   - Redirected to `/admin/dashboard`. Views system status, user list (`/admin/users`), AI provider health (`/admin/ai-provider`).
2. **Teacher Logs In**:
   - Opens `/login`, enters `teacher@univ.edu` / `password123`.
   - Redirected to `/teacher/dashboard`.
   - Clicks **"Problem Packs"** (`/teacher/problem-packs`), then **"Create Problem Pack"** (`/teacher/problem-packs/create`).
   - Enters Code: `PP-LAB-01`, Title: `P1 Array Operations`. Submits form.
   - DB Record Created: `ProblemPack` (`status=DRAFT`) and `ProblemPackVersion` (version 1).
   - On `/teacher/problem-packs/{id}`, clicks **"Freeze / Publish"**.
   - DB Record Updated: `ProblemPack.status = FROZEN`.
3. **Student Logs In**:
   - Opens `/login`, enters `student@univ.edu` / `password123`.
   - Redirected to `/student/dashboard`.
   - Clicks **"Submit Lab"** (`/student/upload`).

---

## 8. 🚨 Critical Workflow Blockers Identified

> [!CAUTION]
> Inspecting the codebase reveals **6 critical workflow blockers** that prevent a real user from completing a end-to-end Teacher → Student submission flow starting from a clean database without manual DB manipulation:

1. **Missing UI to Create a ClassGroup (`classes` table)**:
   - **Finding**: Model `ClassGroup` (`classes` table: `name`, `code`, `teacher_id`, `academic_term`) exists in `app/models/domain.py`, but there is **no HTML template or API POST route in the entire application** to create a class.
2. **Missing UI to Create a LabRound (`lab_rounds` table)**:
   - **Finding**: Model `LabRound` (`lab_rounds` table: `class_id`, `title`, `problem_pack_id`, `start_time`, `end_time`, `status`) requires non-null `class_id` and `problem_pack_id`. However, there is **no UI route or HTML form** for a Teacher or Admin to create a `LabRound`.
3. **Empty Lab Round Dropdown Blocks Student Submission (`/student/upload`)**:
   - **Finding**: `/student/upload` queries `db.query(LabRound).filter_by(status="ACTIVE").all()`. On a clean database, this query returns **0 results**. The template renders an empty `<select name="lab_round_id">` dropdown. Submitting the form fails with `422 Unprocessable Entity` or `400 Bad Request` because `lab_round_id` is missing.
4. **Missing UI to Link Problem Pack to Lab Round**:
   - **Finding**: Although a Teacher can create and freeze a `ProblemPack`, there is no UI workflow allowing the Teacher to associate that `ProblemPack` with a `LabRound` or `ClassGroup`.
5. **Read-Only Admin Management Forms**:
   - **Finding**: `/admin/users` and `/admin/roles` templates display existing database users in HTML tables, but do not contain modal forms or API POST endpoints for Admins to create new users or reassign roles directly from those pages (users must use `/register`).
6. **Orchestrator Triggering Dependency**:
   - **Finding**: Full A1–A11 pipeline orchestration (`EvaluationOrchestrator.run_pipeline`) is invoked in `/test` (Pipeline Test Console) or on-demand when loading submission detail pages, but is not automatically queued via a background Celery worker unless Celery tasks are explicitly triggered.

---

## 9. Demonstration User Story (For Sir)

To demonstrate the application to your sir, follow this exact sequence:

```text
STEP 1 — Admin Observability Check
1. Open http://127.0.0.1:8000/login
2. Log in as Admin (admin@univ.edu / password123)
3. Navigate to "System Health" (/admin/system-health) & "AI Provider" (/admin/ai-provider) to demonstrate Gemini status.

STEP 2 — Teacher Task Creation
1. Log in as Teacher (teacher@univ.edu / password123)
2. Navigate to "Problem Packs" (/teacher/problem-packs) -> Click "Create Problem Pack"
3. Enter Code: PP-DEMO-01, Title: P1 Pointer Search -> Submit
4. Click "Edit Payload" to demonstrate versioned JSON problem specification.
5. Click "Freeze / Publish" -> Status updates to FROZEN.

STEP 3 — Automated Evaluation Demonstration via Test Console
(Since LabRound UI creation is currently unlinked in the main UI, use the Admin Test Console for a full evaluation demonstration)
1. Log in as Admin -> Open "Pipeline Test Console" (/test)
2. Select your Frozen Problem Pack (PP-DEMO-01)
3. Upload a sample C file (program_1) and optional report PDF
4. Click "🚀 Start Full Pipeline Execution"
5. Watch the live visualizer progress through S0 → A1 → A2 → A3 → A4 → A5 → A6 → A7 → A8 → A9 → A10 → A11.
6. Click stage nodes (S0, A1, A2, A3, etc.) to demonstrate live stage outputs, VLM transcriptions, and raw Gemini provider traces.

STEP 4 — Teacher Review & Override
1. Log in as Teacher -> Open "Review Queue" (/teacher/review)
2. Click the submission -> Inspect full A1–A11 audit breakdown & AI risk flags.
3. Submit a Teacher Override (e.g. adjust logic score or add notes) -> Verify TeacherOverride record creation.

STEP 5 — Student Results View
1. Log in as Student (student@univ.edu / password123) -> Open "My Submissions" (/student/submissions)
2. View score, C compilation status, code quality audit, and generated Viva question bank.
```

---

## 10. REAL END-TO-END WORKFLOW SUMMARY

```text
1. SYSTEM INITIALIZATION: DB Schema created; 4 default user accounts provisioned (Student, Teacher, Coordinator, Admin).
2. TEACHER TASK SPECIFICATION: Teacher logs in -> Creates ProblemPack (DRAFT) -> Edits JSON spec (v1, v2) -> Freezes ProblemPack (FROZEN).
3. CLASS & ROUND PROVISIONING (Admin/Database): ClassGroup & ACTIVE LabRound records link Class + ProblemPack.
4. STUDENT INGESTION: Student logs in -> Navigates to /student/upload -> Selects Active LabRound -> Uploads program.c + report.pdf -> System saves files & runs synchronous S0 static analysis (GCC compile + C-AST metrics).
5. PIPELINE EVALUATION: Pipeline runs S0 -> A1 (Standards) / A2 (Logic) / A3 (VLM OCR) -> A4 (Honesty) / A5 (Concept Prober) / A6 (Novelty) -> A7 (Capability Band) -> A8 (Viva Bank) / A9 (Student Report) -> A10 (Classroom Analytics) / A11 (Cohort Analytics).
6. TEACHER REVIEW & OVERRIDE: Teacher inspects submission detail -> Submits override/acceptance -> Grade finalized.
7. STUDENT & COORDINATOR VISIBILITY: Student views score & feedback; Coordinator views cohort analytics.
```
