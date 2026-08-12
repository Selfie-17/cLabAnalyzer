import io
from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient
from fastapi import UploadFile

from app.main import app, seed_demo_users
from app.models import (
    User, Student, LabRound, Submission, ProgramSubmission, ReportPage, SubmissionStatus
)
from app.database.session import SessionLocal
from app.services.submission_service import validate_and_process_submission
from app.api.dependencies import SESSION_COOKIE_NAME

client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def test_submission_ingestion_and_anomaly_detection():
    db = SessionLocal()
    try:
        student = db.query(Student).first()
        lab_round = db.query(LabRound).first()

        assert student is not None
        assert lab_round is not None

        c_files = [
            (1, UploadFile(filename="program1.c", file=io.BytesIO(b"#include <stdio.h>\nint main(){ return 0; }"))),
            (1, UploadFile(filename="program1_dup.c", file=io.BytesIO(b"#include <stdio.h>\nint main(){ return 0; }"))), # duplicate program 1
            (15, UploadFile(filename="program15.c", file=io.BytesIO(b"int main(){ return 0; }"))), # wrong program number (outside 1-11)
            (2, UploadFile(filename="program2.txt", file=io.BytesIO(b"not a c file"))) # wrong file extension
        ]

        report_files = [
            (1, UploadFile(filename="report_p1.jpg", file=io.BytesIO(b"fake_jpeg_header_bytes")), None)  # unmapped page
        ]

        sub, summary = validate_and_process_submission(
            db, student.id, lab_round.id, c_files, report_files
        )

        assert sub.id is not None
        assert sub.status == SubmissionStatus.QUEUED
        assert summary["program_count"] == 4
        assert summary["page_count"] == 1

        # Check detected anomalies
        anomaly_types = [a["type"] for a in summary["anomalies"]]
        assert "duplicate_program" in anomaly_types
        assert "wrong_program" in anomaly_types
        assert "missing_program" in anomaly_types
        assert "unmapped_page" in anomaly_types
        assert "wrong_file" in anomaly_types
    finally:
        db.close()


def test_student_and_teacher_submission_routes():
    db = SessionLocal()
    try:
        lab_round = db.query(LabRound).first()
        assert lab_round is not None
        lab_round_id = lab_round.id
    finally:
        db.close()

    # 1. Login as Student
    res = client.post("/login", data={"email": "student@univ.edu", "password": "password123"})
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie, domain="testserver")

    # 2. GET /student/submissions
    list_res = client.get("/student/submissions")
    assert list_res.status_code == 200
    assert "My Lab Submissions" in list_res.text

    # 3. GET /student/submissions/new
    new_res = client.get("/student/submissions/new")
    assert new_res.status_code == 200
    assert "New Lab Submission Upload" in new_res.text

    # 4. POST /student/submissions/new
    upload_res = client.post(
        "/student/submissions/new",
        data={"lab_round_id": lab_round_id, "map_page_1": 1},
        files={
            "program_1": ("test_binary.c", io.BytesIO(b"#include <stdio.h>\nint main(){printf(\"OK\");return 0;}"), "text/plain"),
            "report_page_1": ("report_p1.jpg", io.BytesIO(b"binaryimgdata"), "image/jpeg")
        }
    )
    assert upload_res.status_code == 303
    redirect_url = upload_res.headers["location"]
    assert "/student/submissions/" in redirect_url

    # 5. GET submission detail
    detail_res = client.get(redirect_url)
    assert detail_res.status_code == 200
    assert "Submission Inspector" in detail_res.text
    assert "test_binary.c" in detail_res.text

    # 6. Login as Teacher and inspect teacher submissions list
    teacher_login = client.post("/login", data={"email": "teacher@univ.edu", "password": "password123"})
    t_cookie = teacher_login.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, t_cookie, domain="testserver")

    t_list = client.get("/teacher/submissions")
    assert t_list.status_code == 200
    assert "Student Submissions Overview" in t_list.text
    assert "Alice Student" in t_list.text
