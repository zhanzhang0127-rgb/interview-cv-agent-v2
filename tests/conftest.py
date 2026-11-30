import sys
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def _offline_and_isolated(monkeypatch, tmp_path):
    """Every test gets an empty data folder, no AI key and no network."""
    def refuse(*_args, **_kwargs):
        raise RuntimeError("tests must not call the real AI; fake requests.post in the test")

    monkeypatch.setattr(requests, "post", refuse)
    monkeypatch.setenv("CV_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("V2_FAKE_AI", raising=False)


@pytest.fixture()
def client():
    from app import create_app

    app = create_app()
    app.config.update(TESTING=True)
    return app.test_client()
