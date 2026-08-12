import enum
from datetime import datetime
from typing import List, Optional, Any, Dict
from sqlalchemy import String, Text, Integer, Float, Boolean, ForeignKey, Enum, JSON, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.session import Base


class UserRole(str, enum.Enum):
    STUDENT = "STUDENT"
    TEACHER = "TEACHER"
    COORDINATOR = "COORDINATOR"
    ADMIN = "ADMIN"


class ProblemPackState(str, enum.Enum):
    DRAFT = "DRAFT"
    REVIEW = "REVIEW"
    APPROVED = "APPROVED"
    FROZEN = "FROZEN"
    ARCHIVED = "ARCHIVED"


class SubmissionStatus(str, enum.Enum):
    SUBMITTED = "SUBMITTED"
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    QUARANTINED = "QUARANTINED"
    HUMAN_REVIEW = "HUMAN_REVIEW"


class CapabilityBand(str, enum.Enum):
    BASIC = "BASIC"
    INTERMEDIATE = "INTERMEDIATE"
    PRO = "PRO"


# 1. User Model
class User(Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), nullable=False, default=UserRole.STUDENT)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    student_profile: Mapped[Optional["Student"]] = relationship("Student", back_populates="user", uselist=False, cascade="all, delete-orphan")
    teacher_profile: Mapped[Optional["Teacher"]] = relationship("Teacher", back_populates="user", uselist=False, cascade="all, delete-orphan")
    coordinator_profile: Mapped[Optional["Coordinator"]] = relationship("Coordinator", back_populates="user", uselist=False, cascade="all, delete-orphan")


# 2. Student Model
class Student(Base):
    __tablename__ = "students"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    roll_number: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    section: Mapped[str] = mapped_column(String(50), nullable=False)
    batch_year: Mapped[int] = mapped_column(Integer, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="student_profile")
    submissions: Mapped[List["Submission"]] = relationship("Submission", back_populates="student", cascade="all, delete-orphan")
    aggregates: Mapped[List["StudentAggregate"]] = relationship("StudentAggregate", back_populates="student", cascade="all, delete-orphan")
    appeals: Mapped[List["Appeal"]] = relationship("Appeal", back_populates="student", cascade="all, delete-orphan")


# 3. Teacher Model
class Teacher(Base):
    __tablename__ = "teachers"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    department: Mapped[str] = mapped_column(String(100), nullable=False)
    designation: Mapped[str] = mapped_column(String(100), nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="teacher_profile")
    classes: Mapped[List["ClassGroup"]] = relationship("ClassGroup", back_populates="teacher")
    problem_packs: Mapped[List["ProblemPack"]] = relationship("ProblemPack", back_populates="created_by")
    examiner_records: Mapped[List["ExaminerRecord"]] = relationship("ExaminerRecord", back_populates="teacher")
    overrides: Mapped[List["TeacherOverride"]] = relationship("TeacherOverride", back_populates="teacher")


# 4. Coordinator Model
class Coordinator(Base):
    __tablename__ = "coordinators"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    department: Mapped[str] = mapped_column(String(100), nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="coordinator_profile")


# 5. ClassGroup Model (table: classes)
class ClassGroup(Base):
    __tablename__ = "classes"

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True)
    academic_term: Mapped[str] = mapped_column(String(50), nullable=False)

    teacher: Mapped[Optional["Teacher"]] = relationship("Teacher", back_populates="classes")
    lab_rounds: Mapped[List["LabRound"]] = relationship("LabRound", back_populates="class_group", cascade="all, delete-orphan")
    analytics: Mapped[List["ClassAnalytics"]] = relationship("ClassAnalytics", back_populates="class_group", cascade="all, delete-orphan")


# 6. LabRound Model
class LabRound(Base):
    __tablename__ = "lab_rounds"

    class_id: Mapped[str] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    problem_pack_id: Mapped[str] = mapped_column(ForeignKey("problem_packs.id", ondelete="RESTRICT"), nullable=False)
    start_time: Mapped[datetime] = mapped_column(nullable=False)
    end_time: Mapped[datetime] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="ACTIVE", nullable=False)

    class_group: Mapped["ClassGroup"] = relationship("ClassGroup", back_populates="lab_rounds")
    problem_pack: Mapped["ProblemPack"] = relationship("ProblemPack", back_populates="lab_rounds")
    submissions: Mapped[List["Submission"]] = relationship("Submission", back_populates="lab_round", cascade="all, delete-orphan")


# 7. ProblemPack Model
class ProblemPack(Base):
    __tablename__ = "problem_packs"

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    code: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    created_by_id: Mapped[str] = mapped_column(ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[ProblemPackState] = mapped_column(Enum(ProblemPackState), default=ProblemPackState.DRAFT, nullable=False)
    current_version_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)

    created_by: Mapped[Optional["Teacher"]] = relationship("Teacher", back_populates="problem_packs")
    versions: Mapped[List["ProblemPackVersion"]] = relationship("ProblemPackVersion", back_populates="problem_pack", cascade="all, delete-orphan")
    lab_rounds: Mapped[List["LabRound"]] = relationship("LabRound", back_populates="problem_pack")


# 8. ProblemPackVersion Model
class ProblemPackVersion(Base):
    __tablename__ = "problem_pack_versions"

    problem_pack_id: Mapped[str] = mapped_column(ForeignKey("problem_packs.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    payload_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)

    problem_pack: Mapped["ProblemPack"] = relationship("ProblemPack", back_populates="versions")


# 9. Submission Model
class Submission(Base):
    __tablename__ = "submissions"

    student_id: Mapped[str] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    lab_round_id: Mapped[str] = mapped_column(ForeignKey("lab_rounds.id", ondelete="CASCADE"), nullable=False, index=True)
    submitted_at: Mapped[datetime] = mapped_column(nullable=False)
    status: Mapped[SubmissionStatus] = mapped_column(Enum(SubmissionStatus), default=SubmissionStatus.QUEUED, nullable=False)

    student: Mapped["Student"] = relationship("Student", back_populates="submissions")
    lab_round: Mapped["LabRound"] = relationship("LabRound", back_populates="submissions")
    programs: Mapped[List["ProgramSubmission"]] = relationship("ProgramSubmission", back_populates="submission", cascade="all, delete-orphan")
    report_pages: Mapped[List["ReportPage"]] = relationship("ReportPage", back_populates="submission", cascade="all, delete-orphan")
    agent_runs: Mapped[List["AgentRun"]] = relationship("AgentRun", back_populates="submission", cascade="all, delete-orphan")
    viva_sessions: Mapped[List["VivaSession"]] = relationship("VivaSession", back_populates="submission", cascade="all, delete-orphan")
    overrides: Mapped[List["TeacherOverride"]] = relationship("TeacherOverride", back_populates="submission", cascade="all, delete-orphan")
    appeals: Mapped[List["Appeal"]] = relationship("Appeal", back_populates="submission", cascade="all, delete-orphan")
    injection_attempts: Mapped[List["InjectionAttempt"]] = relationship("InjectionAttempt", back_populates="submission", cascade="all, delete-orphan")


# 10. ProgramSubmission Model
class ProgramSubmission(Base):
    __tablename__ = "program_submissions"

    submission_id: Mapped[str] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False, index=True)
    program_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source_code: Mapped[str] = mapped_column(Text, nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)

    submission: Mapped["Submission"] = relationship("Submission", back_populates="programs")
    static_analysis: Mapped[Optional["StaticAnalysis"]] = relationship("StaticAnalysis", back_populates="program_submission", uselist=False, cascade="all, delete-orphan")


# 11. ReportPage Model
class ReportPage(Base):
    __tablename__ = "report_pages"

    submission_id: Mapped[str] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False, index=True)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    image_path: Mapped[str] = mapped_column(String(500), nullable=False)
    mapped_program_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    submission: Mapped["Submission"] = relationship("Submission", back_populates="report_pages")


# 12. StaticAnalysis Model
class StaticAnalysis(Base):
    __tablename__ = "static_analyses"

    program_submission_id: Mapped[str] = mapped_column(ForeignKey("program_submissions.id", ondelete="CASCADE"), unique=True, nullable=False)
    static_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    compilation_status: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    program_submission: Mapped["ProgramSubmission"] = relationship("ProgramSubmission", back_populates="static_analysis")


# 13. AgentRun Model
class AgentRun(Base):
    __tablename__ = "agent_runs"

    submission_id: Mapped[str] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(50), default="RUNNING", nullable=False)
    started_at: Mapped[datetime] = mapped_column(nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)

    submission: Mapped["Submission"] = relationship("Submission", back_populates="agent_runs")
    outputs: Mapped[List["AgentOutput"]] = relationship("AgentOutput", back_populates="agent_run", cascade="all, delete-orphan")


# 14. AgentOutput Model
class AgentOutput(Base):
    __tablename__ = "agent_outputs"

    agent_run_id: Mapped[str] = mapped_column(ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    output_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    schema_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    agent_run: Mapped["AgentRun"] = relationship("AgentRun", back_populates="outputs")


# 15. StudentAggregate Model
class StudentAggregate(Base):
    __tablename__ = "student_aggregates"

    student_id: Mapped[str] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    lab_round_id: Mapped[str] = mapped_column(ForeignKey("lab_rounds.id", ondelete="CASCADE"), nullable=False, index=True)
    capability_band: Mapped[CapabilityBand] = mapped_column(Enum(CapabilityBand), default=CapabilityBand.BASIC, nullable=False)
    metrics_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)

    student: Mapped["Student"] = relationship("Student", back_populates="aggregates")


# 16. ClassAnalytics Model
class ClassAnalytics(Base):
    __tablename__ = "class_analytics"

    class_id: Mapped[str] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), nullable=False, index=True)
    lab_round_id: Mapped[str] = mapped_column(ForeignKey("lab_rounds.id", ondelete="CASCADE"), nullable=False, index=True)
    concept_health_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)

    class_group: Mapped["ClassGroup"] = relationship("ClassGroup", back_populates="analytics")


# 17. CohortAnalytics Model
class CohortAnalytics(Base):
    __tablename__ = "cohort_analytics"

    lab_round_id: Mapped[str] = mapped_column(ForeignKey("lab_rounds.id", ondelete="CASCADE"), nullable=False, index=True)
    analytics_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)


# 18. VivaSession Model
class VivaSession(Base):
    __tablename__ = "viva_sessions"

    submission_id: Mapped[str] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(50), default="SCHEDULED", nullable=False)
    questions_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    submission: Mapped["Submission"] = relationship("Submission", back_populates="viva_sessions")
    examiner_records: Mapped[List["ExaminerRecord"]] = relationship("ExaminerRecord", back_populates="viva_session", cascade="all, delete-orphan")


# 19. ExaminerRecord Model
class ExaminerRecord(Base):
    __tablename__ = "examiner_records"

    viva_session_id: Mapped[str] = mapped_column(ForeignKey("viva_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("teachers.id", ondelete="RESTRICT"), nullable=False)
    stage_evaluations_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    viva_session: Mapped["VivaSession"] = relationship("VivaSession", back_populates="examiner_records")
    teacher: Mapped["Teacher"] = relationship("Teacher", back_populates="examiner_records")


# 20. TeacherOverride Model
class TeacherOverride(Base):
    __tablename__ = "teacher_overrides"

    submission_id: Mapped[str] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False, index=True)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("teachers.id", ondelete="RESTRICT"), nullable=False)
    target_field: Mapped[str] = mapped_column(String(100), nullable=False)
    original_value: Mapped[str] = mapped_column(Text, nullable=False)
    override_value: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)

    submission: Mapped["Submission"] = relationship("Submission", back_populates="overrides")
    teacher: Mapped["Teacher"] = relationship("Teacher", back_populates="overrides")


# 21. AuditRecord Model
class AuditRecord(Base):
    __tablename__ = "audit_records"

    entity_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(36), nullable=False)
    changes_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)


# 22. ModelVersion Model
class ModelVersion(Base):
    __tablename__ = "model_versions"

    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    version_tag: Mapped[str] = mapped_column(String(50), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    calibration_runs: Mapped[List["CalibrationRun"]] = relationship("CalibrationRun", back_populates="model_version")


# 23. PromptVersion Model
class PromptVersion(Base):
    __tablename__ = "prompt_versions"

    agent_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    prompt_text: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    version_tag: Mapped[str] = mapped_column(String(50), nullable=False)


# 24. CalibrationRun Model
class CalibrationRun(Base):
    __tablename__ = "calibration_runs"

    model_version_id: Mapped[str] = mapped_column(ForeignKey("model_versions.id", ondelete="CASCADE"), nullable=False)
    cohen_kappa: Mapped[float] = mapped_column(Float, nullable=False)
    score_summary_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)

    model_version: Mapped["ModelVersion"] = relationship("ModelVersion", back_populates="calibration_runs")


# 25. Appeal Model
class Appeal(Base):
    __tablename__ = "appeals"

    submission_id: Mapped[str] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="PENDING", nullable=False)
    resolution_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    submission: Mapped["Submission"] = relationship("Submission", back_populates="appeals")
    student: Mapped["Student"] = relationship("Student", back_populates="appeals")


# 26. InjectionAttempt Model
class InjectionAttempt(Base):
    __tablename__ = "injection_attempts"

    submission_id: Mapped[str] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False, index=True)
    detected_text: Mapped[str] = mapped_column(Text, nullable=False)
    threat_level: Mapped[str] = mapped_column(String(50), default="HIGH", nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="FLAGGED", nullable=False)

    submission: Mapped["Submission"] = relationship("Submission", back_populates="injection_attempts")


# 27. TestRun Model
class TestRun(Base):
    __tablename__ = "test_runs"

    title: Mapped[str] = mapped_column(String(255), default="Pipeline Test Run", nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="RUNNING", nullable=False, index=True)
    started_at: Mapped[datetime] = mapped_column(nullable=False, default=datetime.utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    input_meta_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    stages_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    final_evaluation_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    trace_log: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
