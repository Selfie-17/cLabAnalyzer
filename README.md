# C Lab Automated Evaluation & Viva System

An enterprise-grade, high-throughput automated evaluation platform for first-year C programming university labs. Powered by **Gemini 3.6 Flash** multi-agent AI verification, deterministic S0 static analysis (GCC, ASan/UBSan, AST metrics, test vectors), PyMuPDF handwritten report transcription, and interactive viva generation.

---

## Architecture Overview

```text
Student / Teacher Browser
           ↓
Jinja2 Frontend (Enterprise Light Theme)
           ↓
FastAPI Backend (Python)
           ↓
  ┌───────────────────┬───────────────────┐
  │ Deterministic S0  │ Multi-Agent AI    │
  │ Compiler/Sanitizer│ Gemini 3.6 Flash  │
  └───────────────────┴───────────────────┘
```

---

## Features

* **Primary AI Pipeline**: Powered by **Gemini 3.6 Flash** across all evaluation agents (P0, A1–A11).
* **Deterministic Precedence**: S0 static compilation, sanitizer checks, and AST metrics remain authoritative over LLM outputs.
* **Multimodal Report Processing**: Native PDF rendering via PyMuPDF with base64 transmission to Gemini vision for handwritten OCR transcription and diagram analysis.
* **Security & Key Protection**: `GEMINI_API_KEY` exists exclusively in backend environment variables (`.env`) and is never exposed to browser HTML, JS, or API responses.
* **Enterprise Light Theme**: Professional academic dashboard theme using standard Vanilla CSS tokens and responsive layout.

---

## Prerequisites

* **Python**: 3.10 or higher
* **C Compiler**: GCC (for static S0 analysis)
* **Google Gemini API Key**: Obtain a key from [Google AI Studio](https://aistudio.google.com/)

---

## Environment Setup

1. **Clone or navigate to the repository directory**:
   ```bash
   cd "New Project"
   ```

2. **Install Python Dependencies**:
   ```bash
   pip install fastapi uvicorn pydantic pydantic-settings sqlalchemy httpx google-genai PyMuPDF pytest
   ```

3. **Configure Environment Variables**:
   Create or edit `.env` in the project root:
   ```env
   MODEL_PROVIDER=gemini
   GEMINI_API_KEY=YOUR_GEMINI_API_KEY_HERE
   GEMINI_MODEL=gemini-3.6-flash

   P0_MODEL=gemini-3.6-flash
   A1_MODEL=gemini-3.6-flash
   A2_MODEL=gemini-3.6-flash
   A3_MODEL=gemini-3.6-flash
   A4_MODEL=gemini-3.6-flash
   A5_MODEL=gemini-3.6-flash
   A6_MODEL=gemini-3.6-flash
   A7_MODEL=gemini-3.6-flash
   A8_MODEL=gemini-3.6-flash
   A9_MODEL=gemini-3.6-flash
   A10_MODEL=gemini-3.6-flash
   A11_MODEL=gemini-3.6-flash
   ```

---

## Running the Application

Start the FastAPI backend with Uvicorn:

```bash
python -m uvicorn app.main:app --reload --port 8000
```

Open your browser and navigate to:
**`http://localhost:8000`**

---

## User Guide & How to Use

### 🔑 Demo Login Accounts

All demo accounts use password: `password123`

| Role | Email | Capabilities |
| :--- | :--- | :--- |
| **Teacher** | `teacher@univ.edu` | Problem Pack Manager, Review Console, Accept/Override Grades |
| **Student** | `student1@univ.edu` | Upload `.c` code and handwritten `report.pdf`, View Evaluation |
| **Coordinator**| `coordinator@univ.edu` | Cohort-wide Analytics, Concept Mastery Heatmaps, At-Risk Monitoring |
| **Admin** | `admin@univ.edu` | System Control & Configuration |

---

### 1. Problem Pack Manager (Teacher)
1. Log in as `teacher@univ.edu`.
2. Go to **Problem Packs** (`/teacher/problem-packs`).
3. Click **Create Problem Pack**.
4. P0 agent generates canonical solutions, pitfall taxonomy, fundamental probes, and viva ladder via Gemini 3.6 Flash.
5. Click **Freeze** to activate the Problem Pack for grading.

### 2. Student Submission & Upload (Student)
1. Log in as `student1@univ.edu`.
2. Go to **Lab Submissions** (`/student/upload`).
3. Upload C source code (`program.c`) and handwritten lab report (`report.pdf`).
4. Click **Submit for Automated Evaluation**.

### 3. Submission Inspector (Teacher)
1. Log in as `teacher@univ.edu`.
2. Open the review console (`/teacher/dashboard`).
3. Select a student submission to view:
   * **Source Code**: Numbered C source code with line-level diagnostics.
   * **S0 Static Findings**: Compiler output, ASan memory safety, cyclomatic complexity.
   * **A1 Standards Audit**: Style, MISRA rules, line-specific fixes.
   * **A2 Logic Audit**: Algorithmic correctness & corner cases.
   * **A3 OCR Transcription**: Handwritten text and flowchart diagram analysis.
   * **A8 Viva Sheet**: Stage 1 (Recall), Stage 2 (Twist), Stage 3 (Transfer) viva questions.

### 4. Teacher Review & Grade Override
1. In the Submission Inspector, teachers can:
   * **Accept**: Confirm AI evaluation.
   * **Override**: Adjust scores and log teacher corrections.
   * **Flag / Re-evaluate**: Re-trigger evaluation pipeline.

### 5. Classroom & Cohort Analytics
* **Teacher View** (`/teacher/class-diagnostics`): Class-wide concept mastery, common pitfalls, at-risk students.
* **Coordinator View** (`/coordinator/cohort-diagnostics`): Cross-class health metrics and similarity clusters.

---

## Verification & Testing Commands

### Live Gemini 3.6 Flash API Verification
Run real live Gemini API verification for P0, A1, A2, and A3 (including PDF rendering and telemetry hashing):

```bash
python -m scratch.verify_real_gemini
```

### Automated Unit Test Suite
Run the full pytest suite:

```bash
python -m pytest
```
