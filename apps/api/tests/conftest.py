import os
import sys
import tempfile
from pathlib import Path

# Isolated SQLite DB + storage for every test session. Must run before importing kuwenta.
_tmp = tempfile.mkdtemp(prefix="kuwenta-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["LOCAL_STORAGE_DIR"] = f"{_tmp}/uploads"
os.environ["AUTH_SECRET"] = "test-secret-that-is-at-least-32-bytes-long"
os.environ["MESSENGER_APP_SECRET"] = "app-secret"
os.environ["MESSENGER_VERIFY_TOKEN"] = "verify-me"
for k in ("DOCINTEL_ENDPOINT", "DOCINTEL_KEY", "AOAI_ENDPOINT", "AOAI_KEY", "AOAI_DEPLOYMENT", "MESSENGER_PAGE_TOKEN"):
    os.environ.pop(k, None)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from kuwenta.db import Base, engine  # noqa: E402
from kuwenta.main import app  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[3] / "evals" / "datasets" / "receipts_v1"


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def api():
    return TestClient(app)


def register(api, email="cpa@example.com", firm="Santos Bookkeeping"):
    r = api.post("/auth/register", json={"firm_name": firm, "full_name": "Ana Santos",
                                         "email": email, "password": "a-long-password"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture
def auth(api):
    return register(api)
