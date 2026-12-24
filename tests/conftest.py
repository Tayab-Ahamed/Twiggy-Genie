import os

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_twiggy_auth.db")

from app import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        from scripts.seed import seed

        seed()
        yield test_client

