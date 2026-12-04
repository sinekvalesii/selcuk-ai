import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="selcuk-test-")
os.environ["SELCUK_DATA_DIR"] = _tmp
os.environ["SELCUK_OLLAMA_URL"] = "http://ollama.test"
os.environ["SELCUK_SEARXNG_URL"] = "http://searx.test"
os.environ["SELCUK_COMFYUI_URL"] = "http://comfy.test"
os.environ["SELCUK_WORKFLOWS_DIR"] = str(Path(_tmp) / "workflows")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c
