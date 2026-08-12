import pytest
from fastapi.testclient import TestClient
from app.main import app, seed_demo_users
from app.api.dependencies import SESSION_COOKIE_NAME
from app.services.auth import create_session_token
from app.services.batch_reevaluation_service import BatchReevaluationService, BATCH_JOBS_STORE

client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def get_admin_cookie():
    return create_session_token("admin-user-id", "admin@univ.edu", "ADMIN")


def get_student_cookie():
    return create_session_token("student-user-id", "student@univ.edu", "STUDENT")


def test_admin_system_health_online():
    # Login as admin
    res = client.post("/login", data={"email": "admin@univ.edu", "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]

    client.cookies.set(SESSION_COOKIE_NAME, cookie)
    health_res = client.get("/admin/system-health")
    assert health_res.status_code == 200
    assert "ONLINE" in health_res.text
    assert "DISCONNECTED" not in health_res.text


def test_admin_jobs_empty_state():
    BATCH_JOBS_STORE.clear()

    res = client.post("/login", data={"email": "admin@univ.edu", "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]

    client.cookies.set(SESSION_COOKIE_NAME, cookie)
    jobs_res = client.get("/admin/jobs")
    assert jobs_res.status_code == 200
    assert "No Background Jobs Found" in jobs_res.text


def test_admin_jobs_with_zero_total_submissions():
    BATCH_JOBS_STORE.clear()
    BATCH_JOBS_STORE["job-test-0"] = {
        "id": "job-test-0",
        "version_tag": "v2.0-test",
        "lab_round_id": None,
        "total_submissions": 0,
        "processed_count": 0,
        "success_count": 0,
        "error_count": 0,
        "overrides_preserved_count": 0,
        "status": "COMPLETED",
        "logs": ["Job initialized."],
    }

    res = client.post("/login", data={"email": "admin@univ.edu", "password": "password123"})
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)

    jobs_res = client.get("/admin/batch-jobs/job-test-0")
    assert jobs_res.status_code == 200
    assert "0%" in jobs_res.text
    assert "job-test-0" in jobs_res.text


def test_admin_jobs_with_active_processing_job():
    BATCH_JOBS_STORE.clear()
    BATCH_JOBS_STORE["job-test-active"] = {
        "id": "job-test-active",
        "version_tag": "v2.0-test",
        "lab_round_id": None,
        "total_submissions": 10,
        "processed_count": 5,
        "success_count": 5,
        "error_count": 0,
        "overrides_preserved_count": 1,
        "status": "RUNNING",
        "logs": ["Processing 5/10..."],
    }

    res = client.post("/login", data={"email": "admin@univ.edu", "password": "password123"})
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)

    jobs_res = client.get("/admin/batch-jobs/job-test-active")
    assert jobs_res.status_code == 200
    assert "50.0%" in jobs_res.text
    assert "PROCESSING..." in jobs_res.text


def test_admin_pages_empty_database_audit():
    res = client.post("/login", data={"email": "admin@univ.edu", "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)

    admin_urls = [
        "/admin/dashboard",
        "/admin/users",
        "/admin/roles",
        "/admin/system-health",
        "/admin/ai-provider",
        "/admin/prompts",
        "/admin/audit-log",
        "/admin/configuration",
        "/admin/jobs",
        "/admin/storage",
    ]

    for url in admin_urls:
        response = client.get(url)
        assert response.status_code == 200, f"URL {url} failed with status {response.status_code}"


def test_non_admin_forbidden_access():
    res = client.post("/login", data={"email": "student@univ.edu", "password": "password123"})
    assert res.status_code == 303
    cookie = res.cookies[SESSION_COOKIE_NAME]
    client.cookies.set(SESSION_COOKIE_NAME, cookie)

    forbidden_urls = [
        "/admin/dashboard",
        "/admin/system-health",
        "/admin/jobs",
        "/admin/users",
        "/admin/configuration",
    ]

    for url in forbidden_urls:
        response = client.get(url, headers={"Accept": "text/html"})
        assert response.status_code == 403, f"URL {url} allowed non-admin access!"
