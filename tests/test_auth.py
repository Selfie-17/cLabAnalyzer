import pytest
from fastapi.testclient import TestClient
from app.main import app, seed_demo_users
from app.services.auth import hash_password, verify_password, create_session_token, verify_session_token
from app.api.dependencies import SESSION_COOKIE_NAME

client = TestClient(app, follow_redirects=False)


def setup_module(module):
    seed_demo_users()


def test_password_hashing():
    pw = "secret_password_123"
    hashed = hash_password(pw)
    assert hashed != pw
    assert verify_password(pw, hashed) is True
    assert verify_password("wrong_password", hashed) is False


def test_session_token_serialization():
    token = create_session_token("user-123", "test@univ.edu", "STUDENT")
    data = verify_session_token(token)
    assert data is not None
    assert data["user_id"] == "user-123"
    assert data["role"] == "STUDENT"

    invalid_token = verify_session_token("corrupted.token.signature")
    assert invalid_token is None


def test_login_page_renders():
    response = client.get("/login")
    assert response.status_code == 200
    assert "Sign in to your account" in response.text
    assert "Quick Demo Seed Accounts" in response.text


def test_login_invalid_credentials():
    response = client.post("/login", data={"email": "student@univ.edu", "password": "wrongpassword"})
    assert response.status_code == 401
    assert "Invalid email address or password" in response.text


def test_login_and_logout_student_flow():
    # Login as student
    response = client.post("/login", data={"email": "student@univ.edu", "password": "password123"})
    assert response.status_code == 303
    assert response.headers["location"] == "/student/dashboard"
    assert SESSION_COOKIE_NAME in response.cookies

    cookie = response.cookies[SESSION_COOKIE_NAME]

    # Access Student Dashboard
    client.cookies.set(SESSION_COOKIE_NAME, cookie)
    dash_resp = client.get("/student/dashboard")
    assert dash_resp.status_code == 200
    assert "Welcome, Alice Student" in dash_resp.text

    # Access Teacher Dashboard as Student -> Expect 403 Forbidden Access Denied Page
    teacher_resp = client.get("/teacher/dashboard", headers={"Accept": "text/html"})
    assert teacher_resp.status_code == 403
    assert "Access Denied" in teacher_resp.text

    # Access Teacher Dashboard as Student via API -> Expect 403 Forbidden
    api_resp = client.get("/teacher/dashboard", headers={"Accept": "application/json"})
    assert api_resp.status_code == 403

    # Logout
    logout_resp = client.get("/logout")
    assert logout_resp.status_code == 303
    assert logout_resp.headers["location"] == "/login"


def test_role_dashboards_access_control():
    roles = [
        ("student@univ.edu", "/student/dashboard", "Alice Student"),
        ("teacher@univ.edu", "/teacher/dashboard", "Dr. Smith"),
        ("coordinator@univ.edu", "/coordinator/dashboard", "Prof. Davis"),
        ("admin@univ.edu", "/admin/dashboard", "System Administrator"),
    ]

    for email, target_url, expected_name in roles:
        res = client.post("/login", data={"email": email, "password": "password123"})
        assert res.status_code == 303
        cookie = res.cookies[SESSION_COOKIE_NAME]

        # Fetch authorized dashboard
        client.cookies.set(SESSION_COOKIE_NAME, cookie)
        dash_res = client.get(target_url)
        assert dash_res.status_code == 200
        assert expected_name in dash_res.text


def test_unauthenticated_access_redirects():
    client.cookies.clear()
    html_res = client.get("/student/dashboard", headers={"Accept": "text/html"})
    assert html_res.status_code == 307
    assert html_res.headers["location"] == "/login"

    json_res = client.get("/student/dashboard", headers={"Accept": "application/json"})
    assert json_res.status_code == 401


def test_register_page_renders():
    client.cookies.clear()
    res = client.get("/register")
    assert res.status_code == 200
    assert "Create Account" in res.text


def test_register_new_student_flow():
    client.cookies.clear()
    from app.database.session import SessionLocal
    from app.models.domain import User, Student
    db = SessionLocal()
    st = db.query(Student).filter_by(roll_number="CS2026-999").first()
    if st:
        db.delete(st)
        db.commit()
    u = db.query(User).filter_by(email="newstudent@univ.edu").first()
    if u:
        db.delete(u)
        db.commit()
    db.close()

    res = client.post(
        "/register",
        data={
            "full_name": "New Student",
            "email": "newstudent@univ.edu",
            "password": "password123",
            "role": "STUDENT",
            "roll_number": "CS2026-999"
        }
    )
    assert res.status_code == 303
    assert res.headers["location"] == "/student/dashboard"
    assert SESSION_COOKIE_NAME in res.cookies
