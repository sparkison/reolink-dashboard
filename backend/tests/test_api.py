import pytest
from fastapi.testclient import TestClient

from app import config, main
from tests.fake_hub import JPEG

MANAGER = {"Authorization": "Bearer token"}
DATA = ["/api/status", "/api/events", "/api/events/1/clip", "/api/cameras/0/picture", "/api/summary"]


@pytest.fixture
def client():
    return TestClient(main.app)


@pytest.fixture
def inside(client):
    assert client.post("/api/auth/login", json={"password": "letmein"}).status_code == 200
    return client


@pytest.fixture
def recording():
    """One camera with a picture and a recording that was already fetched."""
    hub = main.hub
    hub.cameras = {0: {"id": 0, "name": "Driveway", "model": "", "doorbell": False, "online": True, "battery": 50,
                       "charging": False, "offline_since": None, "now": []}}
    hub.picture(0).write_bytes(JPEG)
    start, end = hub.span(hub.today())
    main.events.replace(0, start, end, [(start + 1, start + 9, "file", "person")])
    event = main.events.between(start, end)[0]
    (main.clips.folder / f"{event['id']}-{event['ends']}.mp4").write_bytes(b"0123456789")
    yield event
    hub.cameras = {}


def test_nothing_shows_without_the_password(client, recording):
    for path in DATA:
        assert client.get(path).status_code == 401, path
    assert client.post("/api/cameras/0/picture").status_code == 401
    assert client.post("/api/hub/retry").status_code == 401
    assert client.get("/api/health").status_code == 200
    assert client.post("/api/auth/login", json={"password": "wrong"}).status_code == 401
    assert client.get("/api/status").status_code == 401


def test_nothing_shows_when_there_is_no_password(client, monkeypatch, recording):
    monkeypatch.setattr(main.auth, "password", "")
    assert client.get("/api/auth").json() == {"ready": False, "away": False, "authenticated": False}
    assert client.post("/api/auth/login", json={"password": ""}).status_code == 403
    client.cookies.set("reolink_dashboard_admin", main.auth.make_token())
    for path in DATA:
        assert client.get(path).status_code == 401, path


def test_only_at_home_unless_allowed(inside, monkeypatch, recording):
    tunnel = {"Cf-Ray": "abc"}
    assert inside.get("/api/status").status_code == 200
    assert inside.get("/api/auth", headers=tunnel).json()["away"] is True
    for path in DATA:
        assert inside.get(path, headers=tunnel).status_code == 403, path
    assert inside.post("/api/auth/login", json={"password": "letmein"}, headers=tunnel).status_code == 403
    monkeypatch.setattr(config, "ALLOW_AWAY", True)
    assert inside.get("/api/status", headers=tunnel).status_code == 200


def test_looking_around(inside, recording):
    camera = inside.get("/api/status").json()["cameras"][0]
    assert camera["events_today"] == 1
    assert camera["latest"]["kinds"] == ["person"]
    picture = inside.get("/api/cameras/0/picture")
    assert picture.content == JPEG
    assert picture.headers["cache-control"] == "no-store"
    assert inside.get("/api/cameras/7/picture").status_code == 404
    day = inside.get("/api/events").json()
    assert day["complete"] is False  # there is no hub here
    assert day["events"] == [recording]
    assert inside.get("/api/events?day=2020-01-01").status_code == 422
    assert inside.post("/api/cameras/0/picture").status_code == 502


def test_clips_can_be_skipped_around_in(inside, recording):
    part = inside.get(f"/api/events/{recording['id']}/clip", headers={"Range": "bytes=2-4"})
    assert (part.status_code, part.content, part.headers["content-type"]) == (206, b"234", "video/mp4")
    whole = inside.get(f"/api/events/{recording['id']}/clip?download=true")
    assert whole.headers["content-disposition"].startswith("attachment")
    assert inside.get("/api/events/999/clip").status_code == 404


def test_summary_for_dash_manager(client):
    assert client.get("/api/summary", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/api/summary", headers=MANAGER).json()["notices"][0]["id"] == "setup"
    assert client.get("/api/status", headers=MANAGER).status_code == 401  # good for the summary only
