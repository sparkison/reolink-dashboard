import os
import tempfile

os.environ |= {"DATA_DIR": tempfile.mkdtemp(), "ADMIN_PASSWORD": "letmein", "SUMMARY_TOKEN": "token"}
for name in ("HUB_ADDRESS", "HUB_PASSWORD", "ALLOW_AWAY", "LOW_BATTERY"):
    os.environ.pop(name, None)

import pytest  # noqa: E402

from app import hub as hub_module  # noqa: E402
from app.db import Database  # noqa: E402
from app.events import Events  # noqa: E402
from tests import fake_hub  # noqa: E402


@pytest.fixture
def pretend(monkeypatch):
    """The pretend hub, with nothing recorded yet."""
    host = fake_hub.FakeHost
    fresh = {"logins": 0, "made": [], "recordings": [], "labels": [], "offline": set(), "no_labels": False}
    for name, value in fresh.items():
        monkeypatch.setattr(host, name, value)
    monkeypatch.setattr(hub_module, "Host", host)
    return host


@pytest.fixture
def make_hub(pretend, tmp_path):
    def make(password="hubpw"):
        db = Database(tmp_path / "test.db")
        return hub_module.Hub(db, Events(db), tmp_path, "192.0.2.1", "admin", password)
    return make
