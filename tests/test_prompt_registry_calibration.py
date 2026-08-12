import hashlib

from fastapi.testclient import TestClient

from app.api.dependencies import SESSION_COOKIE_NAME
from app.database.session import SessionLocal
from app.main import app, seed_demo_users
from app.models import CalibrationRun, PromptVersion
from app.services.prompt_registry_service import (
    calculate_cohen_kappa,
    hash_prompt,
    register_prompt_version,
    run_model_calibration,
)


client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def _login(role_email: str):
    client.cookies.clear()
    res = client.post("/login", data={"email": role_email, "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)


def test_sha256_hashing_and_prompt_registration():
    prompt_text = "You are A1_StandardsAuditor. Evaluate C coding standards and indentation."
    expected_hash = hashlib.sha256(prompt_text.strip().encode("utf-8")).hexdigest()

    assert hash_prompt(prompt_text) == expected_hash

    db = SessionLocal()
    try:
        pv = register_prompt_version(
            db=db,
            agent_name="A1_StandardsAuditor",
            prompt_text=prompt_text,
            version_tag="v2.0.0",
        )
        assert pv.prompt_hash == expected_hash
        assert pv.agent_name == "A1_StandardsAuditor"
        assert pv.version_tag == "v2.0.0"
    finally:
        db.close()


def test_cohen_kappa_calibration():
    # 1. Perfect agreement
    r1 = [1, 0, 1, 0]
    r2 = [1, 0, 1, 0]
    kappa_perfect = calculate_cohen_kappa(r1, r2)
    assert kappa_perfect == 1.0

    # 2. High agreement
    r3 = [1, 0, 1, 1, 0, 0, 1, 0]
    r4 = [1, 0, 1, 0, 0, 0, 1, 0]
    kappa_high = calculate_cohen_kappa(r3, r4)
    assert kappa_high > 0.60

    # 3. Model Calibration DB Persistence
    db = SessionLocal()
    try:
        calib = run_model_calibration(db)
        assert calib.id is not None
        assert isinstance(calib.cohen_kappa, float)
        assert "interpretation" in calib.score_summary_json
    finally:
        db.close()


def test_prompt_registry_console_and_routes():
    _login("admin@univ.edu")

    # 1. GET /admin/prompts
    res = client.get("/admin/prompts")
    assert res.status_code == 200
    assert "Prompt Registry &amp; Model Calibration" in res.text or "Prompt Registry" in res.text
    assert "Cohen's Kappa" in res.text
    assert "Register New Prompt Version" in res.text

    # 2. POST /admin/prompts
    res_post = client.post(
        "/admin/prompts",
        data={
            "agent_name": "A2_LogicAuditor",
            "version_tag": "v1.2.0",
            "prompt_text": "Audit logic errors, boundary overflow, and infinite loop risks.",
        },
    )
    assert res_post.status_code == 303

    # 3. POST /admin/calibration/run
    res_calib = client.post("/admin/calibration/run")
    assert res_calib.status_code == 303


def test_prompt_registry_rbac():
    client.cookies.clear()
    _login("student@univ.edu")

    res = client.get("/admin/prompts")
    assert res.status_code in [303, 307, 403]
