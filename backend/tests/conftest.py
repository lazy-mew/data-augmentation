import os
import tempfile

os.environ["DA_STORAGE"] = tempfile.mkdtemp(prefix="da_test_")  # phải đặt trước khi import app

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"username": "demo", "password": "demo123"})
        c.headers["Authorization"] = f"Bearer {r.json()['data']['token']}"
        yield c
