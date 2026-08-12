from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_design_system_showcase():
    response = client.get("/design-system")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Jinja2 Component Library" in response.text
    assert "Status Badges" in response.text
    assert "Dense Data Table" in response.text
    assert "Interactive Tabs" in response.text
    assert "Demo Modal Dialog" in response.text
    assert "htmx.org" in response.text


def test_base_layout_structure():
    response = client.get("/")
    assert response.status_code == 200
    assert '<aside class="sidebar">' in response.text
    assert '<header class="header-nav">' in response.text
    assert '<footer class="footer">' in response.text
