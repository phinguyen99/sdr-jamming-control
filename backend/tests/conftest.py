import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JAM_AUTH_REQUIRED", "0")


@pytest.fixture()
def data_dir(monkeypatch):
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("JAM_DATA_DIR", d)
        import app.config as c
        monkeypatch.setattr(c, "DATA_DIR", Path(d))
        import app.db as db
        monkeypatch.setattr(db, "DATA_DIR", Path(d))
        yield Path(d)
