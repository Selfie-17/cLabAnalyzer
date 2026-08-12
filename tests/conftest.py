import pytest
from app.config.settings import settings


@pytest.fixture(autouse=True)
def default_test_model_provider(monkeypatch):
    """
    Autouse fixture for pytest:
    Sets MODEL_PROVIDER to 'mock' for unit tests so they execute deterministically offline without network API calls.
    Live Gemini verification is tested via scratch/verify_real_gemini.py.
    """
    monkeypatch.setattr(settings, "MODEL_PROVIDER", "mock")
