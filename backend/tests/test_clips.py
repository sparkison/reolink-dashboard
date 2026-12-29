"""Against a real server that sends a recording as slowly as a hub, and the app itself, since what matters is what a
browser hears and when."""
import asyncio
import os
from contextlib import asynccontextmanager

import aiohttp
import av
import pytest
import uvicorn
from aiohttp import web

from app import clips as clips_module
from app import main
from app.clips import Clips, HubError, wanted
from tests.fake_camera import film

MP4 = b"\x00\x00\x00\x18ftypisom" + bytes(range(256)) * 24
MP4 = MP4[:6000]
RECORDING = {"id": 1, "camera": 0, "starts": 100, "ends": 120, "file": "f", "kinds": ""}


class PretendHub:
    """Sends the first half, then waits until it's let go."""

    def __init__(self):
        self.asked, self.left, self.go = 0, 0, asyncio.Event()
        self.body, self.with_length, self.cut = MP4, True, False

    async def serve(self, request):
        self.asked += 1
        res = web.StreamResponse(headers={"Content-Length": str(len(self.body))} if self.with_length else {})
        await res.prepare(request)
        try:
            await res.write(self.body[:3000])
            await self.go.wait()
            if self.cut:
                request.transport.close()
                return res
            await res.write(self.body[3000:])
        except (ConnectionError, asyncio.CancelledError):
            self.left += 1
            raise
        return res


@asynccontextmanager
async def pretend_hub():
    hub = PretendHub()
    app = web.Application()
    app.router.add_get("/", hub.serve)
    runner = web.AppRunner(app, handler_cancellation=True, shutdown_timeout=0.1)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    hub.url = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/?token=secret-token"
    try:
        yield hub
    finally:
        hub.go.set()
        await runner.cleanup()


def made(folder, hub):
    async def address(_recording):
        return hub.url
    return Clips(folder, address)


async def whole(copy, *span):
    return b"".join([piece async for piece in copy.read(*span)])


def test_it_begins_before_all_of_it_is_here(tmp_path):
    async def go():
        async with pretend_hub() as hub:
            clips = made(tmp_path, hub)
            copy, same = await asyncio.gather(clips.open(RECORDING), clips.open(RECORDING))
            assert copy is same and hub.asked == 1
            reading = copy.read()
            assert (await anext(reading)) == MP4[:3000]
            everything = asyncio.create_task(whole(copy))
            middle = asyncio.create_task(whole(copy, 2990, 3010))
            await asyncio.sleep(0.05)
            hub.go.set()
            assert await everything == MP4
            assert await middle == MP4[2990:3010]
            assert b"".join([p async for p in reading]) == MP4[3000:]
            path = await clips.open(RECORDING)
            assert path.read_bytes() == MP4
            assert hub.asked == 1 and not clips.copies
    asyncio.run(go())


@pytest.mark.parametrize("what", ["gone", "cut off"])
def test_what_goes_wrong(tmp_path, what):
    async def go():
        async with pretend_hub() as hub:
            hub.cut, hub.body = what == "cut off", MP4 if what == "cut off" else b'{"error": "gone"}'.ljust(4000)
            hub.go.set()
            clips = made(tmp_path, hub)
            with pytest.raises(HubError) as said:
                await whole(await clips.open(RECORDING))
            assert "secret" not in str(said.value)
            assert list(tmp_path.iterdir()) == [] and not clips.copies
    asyncio.run(go())


def test_what_nobody_watches_is_dropped(tmp_path, monkeypatch):
    async def go():
        async with pretend_hub() as hub:
            clips = made(tmp_path, hub)
            skipped = await clips.open(RECORDING)
            watched = await clips.open({**RECORDING, "id": 2})
            await asyncio.sleep(0.05)
            assert skipped.done and list(clips.copies) == ["2-120.mp4"]
            reading = watched.read()
            await anext(reading)
            await clips.open({**RECORDING, "id": 3})
            assert "2-120.mp4" in clips.copies  # someone is watching that one
            await reading.aclose()
            monkeypatch.setattr(clips_module, "UNWATCHED", 1)
            async with asyncio.timeout(4):
                while clips.copies:
                    await asyncio.sleep(0.05)
            assert list(tmp_path.iterdir()) == []
    asyncio.run(go())


@pytest.mark.parametrize("with_length", [True, False])
def test_what_browsers_get(monkeypatch, tmp_path, with_length):
    async def go():
        async with pretend_hub() as hub:
            hub.with_length = with_length
            monkeypatch.setattr(main, "clips", made(tmp_path, hub))
            start, end = main.hub.span(main.hub.today())
            main.events.replace(5, start, end, [(start + 1, start + 21, "f", "")])
            event = main.events.between(start, end, 5)[0]["id"]
            server = uvicorn.Server(uvicorn.Config(main.app, port=0, log_level="error", lifespan="off"))
            running = asyncio.create_task(server.serve())
            while not server.started:
                await asyncio.sleep(0.01)
            url = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}/api/events/{event}/clip"
            cookies = {"reolink_dashboard_admin": main.auth.make_token()}
            async with aiohttp.ClientSession(cookies=cookies, cookie_jar=aiohttp.CookieJar(unsafe=True)) as browser:
                async with browser.get(url, headers={"Range": "bytes=0-"}) as chrome:
                    assert chrome.status == 200 and "Accept-Ranges" not in chrome.headers
                    assert await chrome.content.readexactly(3000) == MP4[:3000]  # with half of it still to come
                    probe = asyncio.create_task(browser.get(url, headers={"Range": "bytes=0-1"}))
                    await asyncio.sleep(0.15)
                    assert probe.done() is with_length
                    hub.go.set()
                    safari = await probe
                    assert (safari.status, safari.headers["Content-Range"]) == (206, "bytes 0-1/6000")
                    assert await safari.read() == MP4[:2]
                    assert await chrome.content.read() == MP4[3000:]
                async with browser.get(url, headers={"Range": "bytes=5990-"}) as later:
                    assert (later.status, await later.read()) == (206, MP4[5990:])
                # closing the page lets the hub go too
                hub.go.clear()
                (tmp_path / f"{event}-{start + 21}.mp4").unlink()
                gone = await browser.get(url)
                await gone.content.readexactly(100)
                gone.close()
                monkeypatch.setattr(clips_module, "UNWATCHED", 1)
                async with asyncio.timeout(5):
                    while main.clips.copies:
                        await asyncio.sleep(0.05)
            server.should_exit = True
            await running
            main.events.replace(5, start, end, [])
    asyncio.run(go())


def test_old_clips_make_room(tmp_path, monkeypatch):
    monkeypatch.setattr(clips_module, "KEPT", 25)
    for i in range(4):
        (tmp_path / f"{i}-1.mp4").write_bytes(b"x" * 10)
        os.utime(tmp_path / f"{i}-1.mp4", (i, i))
    clips = Clips(tmp_path, None)
    clips._trim(tmp_path / "3-1.mp4")
    assert sorted(f.name for f in tmp_path.iterdir()) == ["2-1.mp4", "3-1.mp4"]


def test_ranges():
    assert wanted(None) is wanted("bytes=0-") is wanted("bytes=-5") is None
    assert (wanted("bytes=5-"), wanted("bytes=5-9")) == ((5, None), (5, 10))


def test_all_of_it_can_be_skipped_around_in(tmp_path):
    """The hub sends a file without an index."""
    source = film(tmp_path / "film.mp4")
    folder = tmp_path / "clips"
    clips = Clips(folder, None)
    recording = {"id": 1, "ends": 2}
    with av.open(source) as old, av.open(str(folder / "1-2.mp4"), "w", options={
            "movflags": "frag_keyframe+empty_moov+default_base_moof"}) as new:
        stream = new.add_stream_from_template(old.streams.video[0])
        for packet in old.demux(video=0):
            if packet.dts is not None:
                packet.stream = stream
                new.mux(packet)

    async def go():
        assert await clips.whole({"id": 9, "ends": 9}) is None
        whole = await clips.whole(recording)
        data = whole.read_bytes()
        assert data.index(b"moov") < data.index(b"mdat")
        assert b"moof" not in data
        with av.open(str(whole)) as video:
            assert video.duration == 4_000_000
            assert sum(1 for _ in video.decode(video=0)) == 60
        assert (folder / "1-2.mp4").is_file()  # someone may still be watching it
        (folder / "3-4.mp4").write_bytes(b"not a video")
        assert (await clips.whole({"id": 3, "ends": 4})).name == "3-4.mp4"
        assert not list(folder.glob("*.part"))
    asyncio.run(go())
