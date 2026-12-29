from app import main
from app.layout import shape
from tests.test_api import client, inside  # noqa: F401


def jpeg(wide, high):
    size = high.to_bytes(2, "big") + wide.to_bytes(2, "big")
    return b"\xff\xd8\xff\xe0\x00\x04ab\xff\xc0\x00\x0b\x08" + size + b"\x01\x01\x11\x00"


def test_arranging(client, inside, monkeypatch):  # noqa: F811
    names = {0: (1536, 432), 1: (1536, 432), 2: (640, 480), 3: (640, 360)}
    monkeypatch.setattr(main.hub, "cameras", {c: {"id": c, "online": True} for c in names})
    for c, size in names.items():
        main.hub.picture(c).write_bytes(jpeg(*size))

    def cameras():
        return [(c["id"], c["width"]) for c in inside.get("/api/status").json()["cameras"]]

    assert inside.get("/api/status").json()["cameras"][-1]["shape"] == 3.556
    assert [c for c, _ in cameras()] == [2, 3, 0, 1]  # the extra-wide ones share the last row
    new = {"order": [3, 0, 2], "widths": {"0": "full"}}
    assert inside.put("/api/layout", json=new).status_code == 200
    assert cameras() == [(3, "normal"), (0, "full"), (2, "normal"), (1, "normal")]  # the one it didn't know comes last
    assert inside.put("/api/layout", json={"order": [1], "widths": {"0": "huge"}}).status_code == 422
    client.cookies.clear()
    assert client.put("/api/layout", json=new).status_code == 401
    for c in names:
        main.hub.picture(c).unlink()
    main.db.set_setting("layout", {"order": []})


def test_shapes(tmp_path):
    file = tmp_path / "a.jpg"
    assert shape(file) is None
    for data in (b"", b"\xff\xd8 a picture", jpeg(640, 0), jpeg(640, 480)[:12]):
        file.write_bytes(data)
        assert shape(file) is None
