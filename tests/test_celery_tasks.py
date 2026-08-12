from datetime import datetime, timezone

from app.database.session import SessionLocal
from app.main import seed_demo_users
from app.models import ClassGroup, LabRound, ProgramSubmission, ReportPage, Student, Submission
from app.tasks.evaluation_tasks import (
    run_agent,
    run_batch,
    run_class_aggregation,
    run_cohort_aggregation,
    run_ocr,
    run_s0,
    run_student_aggregation,
)


def setup_module(module):
    seed_demo_users()


def _build_submission(db):
    student = db.query(Student).first()
    lab_round = db.query(LabRound).first()

    sub = Submission(
        student_id=student.id,
        lab_round_id=lab_round.id,
        submitted_at=datetime.now(timezone.utc),
        status="QUEUED",
    )
    db.add(sub)
    db.commit()

    db.add(
        ProgramSubmission(
            submission_id=sub.id,
            program_number=1,
            source_code="#include <stdio.h>\nint main() { printf(\"task test\\n\"); return 0; }",
            filename="task_test.c",
        )
    )
    db.add(
        ReportPage(
            submission_id=sub.id,
            page_number=1,
            image_path="page1.jpg",
            mapped_program_number=1,
        )
    )
    db.commit()
    return sub


def test_run_s0_task():
    db = SessionLocal()
    try:
        sub = _build_submission(db)
        res = run_s0(sub.id)
        assert res["status"] == "completed"
        assert res["programs_analyzed"] == 1
    finally:
        db.close()


def test_run_ocr_task():
    db = SessionLocal()
    try:
        sub = _build_submission(db)
        res = run_ocr(sub.id)
        assert res["status"] in ["completed", "quarantined"]
        assert "ocr_result" in res
    finally:
        db.close()


def test_run_agent_task():
    db = SessionLocal()
    try:
        sub = _build_submission(db)
        res = run_agent(sub.id, "A1_StandardsAuditor")
        assert res["status"] == "completed"
        assert res["agent_name"] == "A1_StandardsAuditor"

        # Invalid agent test
        res_inv = run_agent(sub.id, "NonExistentAgent")
        assert res_inv["status"] == "failed"
    finally:
        db.close()


def test_run_student_class_and_cohort_aggregations():
    db = SessionLocal()
    try:
        student = db.query(Student).first()
        lab_round = db.query(LabRound).first()
        class_group = db.query(ClassGroup).first()

        res_stud = run_student_aggregation(student.id, lab_round.id)
        assert res_stud["status"] == "completed"

        res_cls = run_class_aggregation(class_group.id, lab_round.id)
        assert res_cls["status"] == "completed"

        res_coh = run_cohort_aggregation(lab_round.id)
        assert res_coh["status"] == "completed"
    finally:
        db.close()


def test_run_batch_task():
    db = SessionLocal()
    try:
        sub1 = _build_submission(db)
        sub2 = _build_submission(db)
        res = run_batch([sub1.id, sub2.id])
        assert res["status"] == "completed"
        assert res["total_batch_size"] == 2
        assert sub1.id in res["results"]
        assert sub2.id in res["results"]
    finally:
        db.close()
