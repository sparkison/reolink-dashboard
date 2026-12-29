import asyncio
import io
import logging
import time

import av
import pytest
from fastapi.testclient import TestClient

from app import live as live_module
from app import main
from app.clips import HubError
from app.live import Live
from tests.fake_camera import FakeCamera, film


@pytest.fixture(scope="module")
def short_film(tmp_path_factory):
    return film(tmp_path_factory.mktemp("film") / "a.mp4")


@pytest.fixture
def camera(short_film):
    camera = FakeCamera(short_film)
    yield camera
    camera.server.close()


def lives(url):
    async def address(_camera, _quality):
        return url
    return Live(address)


async def collect(stream, seconds):
    return b"".join([piece async for piece in stream.read(seconds)])


def pictures(data):
    """Every picture in it decodes, and these are their times."""
    with av.open(io.BytesIO(data)) as video:
        return [f.time for f in video.decode(video=0)]


async def gone(true, seconds=8):
    async with asyncio.timeout(seconds):
        while not true():
            await asyncio.sleep(0.05)


def test_two_people_share_one_connection(camera):
    async def go():
        live = lives(camera.url)
        first = await live.open(0, "sub")
        assert first.type.startswith('video/mp4; codecs="avc1.')
        early = asyncio.create_task(collect(first, 3))
        await asyncio.sleep(1.5)  # in between two whole pictures
        assert await live.open(0, "sub") is first
        for data in (await collect(first, 1.5), await early):
            times = pictures(data)
            assert len(times) > 15
            assert max(b - a for a, b in zip(times, times[1:], strict=False)) < 0.2
        assert camera.connections == 1
        await gone(lambda: not live.streams and not camera.open)
    asyncio.run(go())


def test_a_clock_that_jumps(camera):
    camera.jump = 90000 * 3600

    async def go():
        live = lives(camera.url)
        times = pictures(await collect(await live.open(0, "sub"), 3))
        assert len(times) > 30
        assert times[-1] < 6
        live.close()
    asyncio.run(go())


def test_h265_is_packed_so_that_safari_plays_it(tmp_path):
    async def go():
        stream = await lives(film(tmp_path / "b.mp4", "libx265", 2)).open(0, "main")
        assert stream.type.startswith('video/mp4; codecs="hvc1.1.6.L')
        assert b"hvc1" in stream.start
    asyncio.run(go())


def test_only_a_few_at_once(camera, monkeypatch):
    monkeypatch.setattr(live_module, "AT_ONCE", 1)

    async def go():
        live = lives(camera.url)
        watching = asyncio.create_task(collect(await live.open(0, "sub"), 2))
        await asyncio.sleep(0.2)
        with pytest.raises(HubError, match="already open"):
            await live.open(1, "sub")
        await watching
        await live.open(1, "sub")  # nobody watches the first one now
        live.close()
    asyncio.run(go())


def test_a_slow_viewer_skips_to_live(camera, monkeypatch):
    monkeypatch.setattr(live_module, "BEHIND", 10)

    async def go():
        live = lives(camera.url)
        stream = await live.open(0, "sub")
        reading = stream.read(60)
        await anext(reading)
        await asyncio.sleep(4)
        assert all(q.qsize() < 20 for q in stream.viewers)
        await reading.aclose()
        live.close()
    asyncio.run(go())


def test_problems_never_show_the_password(caplog):
    caplog.set_level(logging.DEBUG)

    async def go():
        with pytest.raises(HubError, match="RTSP") as refused:
            await lives("rtsp://admin:secret-password@127.0.0.1:1/x").open(0, "sub")
        with pytest.raises(HubError, match="asleep") as missing:
            await lives("/nowhere/secret-password.mp4").open(0, "sub")
        return f"{refused.value}{missing.value}"
    assert "secret-password" not in asyncio.run(go()) + caplog.text


def test_over_the_web(camera, monkeypatch):
    async def address(_camera, _quality):
        return camera.url
    monkeypatch.setattr(main, "live", Live(address))
    monkeypatch.setattr(main, "LIVE_BATTERY", 1)
    monkeypatch.setattr(main.hub, "cameras", {0: {"id": 0, "battery": 50}, 1: {"id": 1, "battery": None}})
    with TestClient(main.app) as client:
        assert client.get("/api/cameras/0/live").status_code == 401
        client.post("/api/auth/login", json={"password": "letmein"})
        assert client.get("/api/cameras/0/live", headers={"Cf-Ray": "a"}).status_code == 403
        assert client.get("/api/cameras/9/live").status_code == 404
        assert client.get("/api/cameras/0/live?quality=other").status_code == 422
        began = time.monotonic()
        answer = client.get("/api/cameras/0/live")  # ends by itself: this camera is on a battery
        assert time.monotonic() - began < 6
        assert (answer.headers["x-seconds"], answer.headers["cache-control"]) == ("1", "no-store")
        assert "avc1" in answer.headers["content-type"]
        assert pictures(answer.content)
