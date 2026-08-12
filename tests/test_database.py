from datetime import datetime, timezone
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import (
    Base, User, Student, Teacher, Coordinator, ClassGroup, LabRound,
    ProblemPack, ProblemPackVersion, Submission, ProgramSubmission,
    ReportPage, StaticAnalysis, AgentRun, AgentOutput, StudentAggregate,
    ClassAnalytics, CohortAnalytics, VivaSession, ExaminerRecord,
    TeacherOverride, AuditRecord, ModelVersion, PromptVersion,
    CalibrationRun, Appeal, InjectionAttempt, UserRole, ProblemPackState,
    SubmissionStatus, CapabilityBand
)
from app.database.repository import BaseRepository

TEST_DATABASE_URL = "sqlite:///:memory:"


@pytest.fixture
def db_session():
    engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def test_user_and_student_teacher_creation(db_session):
    # Create Student User
    student_user = User(
        email="student@university.edu",
        password_hash="hashed_pw_123",
        role=UserRole.STUDENT,
        full_name="Alice Student"
    )
    db_session.add(student_user)
    db_session.commit()
    assert student_user.id is not None

    student_profile = Student(
        user_id=student_user.id,
        roll_number="CS2026-001",
        section="A",
        batch_year=2026
    )
    db_session.add(student_profile)

    # Create Teacher User
    teacher_user = User(
        email="prof@university.edu",
        password_hash="hashed_pw_456",
        role=UserRole.TEACHER,
        full_name="Dr. Smith"
    )
    db_session.add(teacher_user)
    db_session.commit()

    teacher_profile = Teacher(
        user_id=teacher_user.id,
        department="Computer Science",
        designation="Associate Professor"
    )
    db_session.add(teacher_profile)
    db_session.commit()

    # Query & Verify
    retrieved_student = db_session.query(Student).filter_by(roll_number="CS2026-001").first()
    assert retrieved_student is not None
    assert retrieved_student.user.full_name == "Alice Student"

    retrieved_teacher = db_session.query(Teacher).filter_by(department="Computer Science").first()
    assert retrieved_teacher is not None
    assert retrieved_teacher.user.email == "prof@university.edu"


def test_full_submission_hierarchy_and_cascade(db_session):
    # Setup prerequisite entities
    student_user = User(email="s1@test.com", password_hash="pw", role=UserRole.STUDENT, full_name="S1")
    teacher_user = User(email="t1@test.com", password_hash="pw", role=UserRole.TEACHER, full_name="T1")
    db_session.add_all([student_user, teacher_user])
    db_session.commit()

    student = Student(user_id=student_user.id, roll_number="R1", section="A", batch_year=2026)
    teacher = Teacher(user_id=teacher_user.id, department="CS", designation="Prof")
    db_session.add_all([student, teacher])
    db_session.commit()

    class_group = ClassGroup(name="C Programming 101", code="CS101", teacher_id=teacher.id, academic_term="Fall 2026")
    db_session.add(class_group)
    db_session.commit()

    pack = ProblemPack(title="Lab 1 - Pointers & Arrays", code="PP-LAB-01", created_by_id=teacher.id, status=ProblemPackState.APPROVED)
    db_session.add(pack)
    db_session.commit()

    pack_ver = ProblemPackVersion(problem_pack_id=pack.id, version_number=1, payload_json={"problems": [1, 2, 3]})
    db_session.add(pack_ver)
    db_session.commit()

    now = datetime.now(timezone.utc)
    lab_round = LabRound(class_id=class_group.id, title="Round 1", problem_pack_id=pack.id, start_time=now, end_time=now)
    db_session.add(lab_round)
    db_session.commit()

    # Create Submission
    sub = Submission(student_id=student.id, lab_round_id=lab_round.id, submitted_at=now, status=SubmissionStatus.PROCESSING)
    db_session.add(sub)
    db_session.commit()

    prog = ProgramSubmission(submission_id=sub.id, program_number=1, source_code="#include <stdio.h>\nint main(){return 0;}", filename="prog1.c")
    db_session.add(prog)
    db_session.commit()

    static_analysis = StaticAnalysis(program_submission_id=prog.id, static_json={"warnings": 0}, compilation_status=True, score=100.0)
    db_session.add(static_analysis)

    report_page = ReportPage(submission_id=sub.id, page_number=1, image_path="/images/p1.jpg", mapped_program_number=1)
    db_session.add(report_page)

    agent_run = AgentRun(submission_id=sub.id, agent_name="A1_Standards", status="COMPLETED", started_at=now, completed_at=now)
    db_session.add(agent_run)
    db_session.commit()

    agent_output = AgentOutput(agent_run_id=agent_run.id, output_json={"style_score": 95}, schema_valid=True)
    db_session.add(agent_output)

    viva = VivaSession(submission_id=sub.id, status="COMPLETED", questions_json={"q1": "Explain pointer"}, score=9.0)
    db_session.add(viva)
    db_session.commit()

    # Verify query relationships
    saved_sub = db_session.get(Submission, sub.id)
    assert len(saved_sub.programs) == 1
    assert saved_sub.programs[0].static_analysis.compilation_status is True
    assert len(saved_sub.report_pages) == 1
    assert len(saved_sub.agent_runs) == 1
    assert saved_sub.agent_runs[0].outputs[0].output_json["style_score"] == 95

    # Test Cascade Delete
    db_session.delete(saved_sub)
    db_session.commit()

    assert db_session.get(ProgramSubmission, prog.id) is None
    assert db_session.get(ReportPage, report_page.id) is None
    assert db_session.get(AgentRun, agent_run.id) is None


def test_analytics_audit_and_overrides(db_session):
    u = User(email="t2@test.com", password_hash="pw", role=UserRole.TEACHER, full_name="T2")
    db_session.add(u)
    db_session.commit()
    t = Teacher(user_id=u.id, department="CS", designation="Lecturer")
    db_session.add(t)
    db_session.commit()

    # Audit record test
    audit = AuditRecord(entity_type="Submission", entity_id="sub-123", action="OVERRIDE", actor_id=t.id, changes_json={"score": [80, 95]})
    db_session.add(audit)

    # Prompt version & Model version
    mv = ModelVersion(provider="ollama", model_name="llama3:8b", version_tag="v1.0", is_active=True)
    db_session.add(mv)
    db_session.commit()

    pv = PromptVersion(agent_name="A1_Standards", prompt_text="Check standards...", prompt_hash="abc123hash", version_tag="v1.0")
    db_session.add(pv)

    calib = CalibrationRun(model_version_id=mv.id, cohen_kappa=0.85, score_summary_json={"pass": True})
    db_session.add(calib)
    db_session.commit()

    # Query verification
    res_audit = db_session.query(AuditRecord).filter_by(entity_id="sub-123").first()
    assert res_audit.action == "OVERRIDE"

    res_calib = db_session.query(CalibrationRun).filter_by(model_version_id=mv.id).first()
    assert res_calib.cohen_kappa == 0.85


def test_base_repository(db_session):
    repo = BaseRepository(User, db_session)
    new_user = User(email="repo@test.com", password_hash="secret", role=UserRole.STUDENT, full_name="Repo User")
    created = repo.create(new_user)
    assert created.id is not None

    retrieved = repo.get_by_id(created.id)
    assert retrieved.email == "repo@test.com"

    updated = repo.update(created.id, {"full_name": "Updated Repo User"})
    assert updated.full_name == "Updated Repo User"

    deleted = repo.delete(created.id)
    assert deleted is True
    assert repo.get_by_id(created.id) is None
