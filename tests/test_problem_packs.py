import uuid
import pytest
from fastapi.testclient import TestClient

from app.main import app, seed_demo_users
from app.models import ProblemPack, ProblemPackVersion, ProblemPackState
from app.database.session import SessionLocal
from app.services.problem_pack_service import (
    create_problem_pack, update_problem_pack, transition_problem_pack_state, duplicate_problem_pack
)
from app.api.dependencies import SESSION_COOKIE_NAME

client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def test_create_and_version_problem_pack():
    db = SessionLocal()
    try:
        code = f"PP-TEST-{uuid.uuid4().hex[:6].upper()}"
        pack = create_problem_pack(db, teacher_id=None, title="Test Array Lab", code=code)
        assert pack.id is not None
        assert pack.status == ProblemPackState.DRAFT
        assert pack.current_version_id is not None

        # Check version 1
        ver1 = db.get(ProblemPackVersion, pack.current_version_id)
        assert ver1.version_number == 1
        assert "programs" in ver1.payload_json

        # Update problem pack payload -> should create version 2
        new_payload = ver1.payload_json.copy()
        new_payload["title"] = "Updated Test Array Lab"
        updated_pack = update_problem_pack(db, pack.id, "Updated Test Array Lab", new_payload)

        ver2 = db.get(ProblemPackVersion, updated_pack.current_version_id)
        assert ver2.version_number == 2
        assert updated_pack.title == "Updated Test Array Lab"
    finally:
        db.close()


def test_freeze_enforcement():
    db = SessionLocal()
    try:
        code = f"PP-FREEZE-{uuid.uuid4().hex[:6].upper()}"
        pack = create_problem_pack(db, teacher_id=None, title="Pointers Freeze Test", code=code)
        transition_problem_pack_state(db, pack.id, ProblemPackState.FROZEN)

        fresh_pack = db.get(ProblemPack, pack.id)
        assert fresh_pack.status == ProblemPackState.FROZEN

        # Attempt to edit frozen pack -> Expect ValueError
        with pytest.raises(ValueError, match="Cannot edit a FROZEN Problem Pack"):
            update_problem_pack(db, pack.id, "Hacked Title", {})
    finally:
        db.close()


def test_duplicate_problem_pack():
    db = SessionLocal()
    try:
        code = f"PP-ORIG-{uuid.uuid4().hex[:6].upper()}"
        pack = create_problem_pack(db, teacher_id=None, title="Original Pack", code=code)
        cloned = duplicate_problem_pack(db, pack.id, teacher_id=None)

        assert cloned.id != pack.id
        assert cloned.status == ProblemPackState.DRAFT
        assert "Copy" in cloned.title
    finally:
        db.close()


def test_teacher_problem_pack_web_routes():
    # Login as Teacher
    res = client.post("/login", data={"email": "teacher@univ.edu", "password": "password123"})
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)

    # 1. List packs
    list_res = client.get("/teacher/problem-packs")
    assert list_res.status_code == 200
    assert "Problem Packs Library" in list_res.text
    assert "PP-LAB-01" in list_res.text

    # 2. Create pack via Form
    code = f"PP-WEB-{uuid.uuid4().hex[:6].upper()}"
    create_res = client.post("/teacher/problem-packs", data={"code": code, "title": "Web Created Pack"})
    assert create_res.status_code == 303

    db = SessionLocal()
    created_id = None
    try:
        created = db.query(ProblemPack).filter_by(code=code).first()
        assert created is not None
        created_id = created.id
    finally:
        db.close()

    # 3. Detail page
    detail_res = client.get(f"/teacher/problem-packs/{created_id}")
    assert detail_res.status_code == 200
    assert "Web Created Pack" in detail_res.text

    # 4. State transition to FROZEN
    state_res = client.post(f"/teacher/problem-packs/{created_id}/state", data={"target_state": "FROZEN"})
    assert state_res.status_code == 303

    # 5. Attempt edit on frozen pack -> 400 Bad Request
    edit_res = client.get(f"/teacher/problem-packs/{created_id}/edit")
    assert edit_res.status_code == 400


def test_sum_of_numbers_creation_and_zero_binary_search_defaults():
    db = SessionLocal()
    try:
        code = f"PP-SUM-{uuid.uuid4().hex[:6].upper()}"
        title = "Sum of Numbers"
        statement = "Write a C program that reads N integers and prints their sum."
        input_format = "First line N, followed by N integers."
        output_format = "Single integer sum."
        constraints = "1 <= N <= 1000"
        sample_in = "5\n1 2 3 4 5"
        sample_out = "15"

        test_vectors = [{"input": sample_in, "expected_output": sample_out, "weight": 1.0}]

        pack = create_problem_pack(
            db=db,
            teacher_id=None,
            title=title,
            code=code,
            statement=statement,
            input_format=input_format,
            output_format=output_format,
            constraints=constraints,
            test_vectors=test_vectors
        )

        ver1 = db.get(ProblemPackVersion, pack.current_version_id)
        payload = ver1.payload_json

        # 1. Title & Statement check
        assert payload["title"] == "Sum of Numbers"
        assert payload["statement"] == statement

        # 2. ZERO Binary Search check
        payload_str = str(payload)
        assert "Binary Search" not in payload_str
        assert "Index: 3" not in payload_str
        assert "P1-P11 canonical problems" not in payload_str

        # 3. Test vectors check
        progs = payload["programs"]
        assert len(progs) == 1
        assert progs[0]["test_vectors"][0]["expected_output"] == "15"

        # 4. Freeze check
        transition_problem_pack_state(db, pack.id, ProblemPackState.FROZEN)
        frozen_ver = db.get(ProblemPackVersion, pack.current_version_id)
        assert frozen_ver.payload_json["title"] == "Sum of Numbers"
        assert "Binary Search" not in str(frozen_ver.payload_json)

    finally:
        db.close()


def test_web_create_teacher_problem_and_student_visibility():
    from app.models import ClassGroup, LabRound, Student, User
    res = client.post("/login", data={"email": "teacher@univ.edu", "password": "password123"})
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)

    code = f"PP-TEACH-{uuid.uuid4().hex[:6].upper()}"
    create_res = client.post(
        "/teacher/problem-packs",
        data={
            "code": code,
            "title": "Sum of Numbers",
            "statement": "Write a C program that reads N integers and prints their sum.",
            "input_format": "N followed by N integers",
            "output_format": "Single integer sum",
            "constraints": "N <= 100",
            "sample_input": "3\n10 20 30",
            "sample_output": "60"
        }
    )
    assert create_res.status_code == 303

    db = SessionLocal()
    try:
        pack = db.query(ProblemPack).filter_by(code=code).first()
        assert pack is not None

        # Verify DB Version 1 payload
        ver = db.get(ProblemPackVersion, pack.current_version_id)
        assert ver.payload_json["title"] == "Sum of Numbers"
        assert "Binary Search" not in str(ver.payload_json)
        assert "Index: 3" not in str(ver.payload_json)

        # Freeze pack
        freeze_res = client.post(f"/teacher/problem-packs/{pack.id}/state", data={"target_state": "FROZEN"})
        assert freeze_res.status_code == 303

        # Create Class & Lab Round referencing this frozen problem pack
        teacher_user = db.query(User).filter_by(email="teacher@univ.edu").first()
        teacher_profile = teacher_user.teacher_profile

        cg = ClassGroup(name="CS-A 2026", code=f"CS-A-{uuid.uuid4().hex[:4]}", teacher_id=teacher_profile.id, academic_term="Fall 2026")
        db.add(cg)
        db.commit()

        lr = LabRound(class_id=cg.id, title="Lab Round Sum Test", problem_pack_id=pack.id, start_time=ver.created_at, end_time=ver.created_at, status="ACTIVE")
        db.add(lr)
        db.commit()

        client.cookies.clear()
        s_res = client.post("/login", data={"email": "student@univ.edu", "password": "password123"})
        s_cookie = s_res.cookies[SESSION_COOKIE_NAME]
        up_res = client.get("/student/submissions/upload", headers={"Cookie": f"{SESSION_COOKIE_NAME}={s_cookie}"})
        assert up_res.status_code == 200
        assert "Lab Round Sum Test" in up_res.text

    finally:
        db.close()

