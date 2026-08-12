from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_root_page():
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "C Lab Automated Evaluation" in response.text
    assert "Module 0: Foundation" in response.text


def test_static_files():
    response = client.get("/static/css/main.css")
    assert response.status_code == 200
    assert "--bg-page" in response.text
