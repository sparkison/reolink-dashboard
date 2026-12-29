"""Recordings, copied from the hub when someone opens one. The hub sends them only a little faster than they play, so
one can be watched while the rest is still arriving."""
import asyncio
import contextlib
import logging
import os
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path

import aiohttp
import av
from reolink_aio.exceptions import ReolinkError

log = logging.getLogger("reolink-dashboard.clips")
PROBLEMS = (ReolinkError, aiohttp.ClientError, TimeoutError, OSError)
LONGEST = 500 * 1024 * 1024
KEPT = 500 * 1024 * 1024
AT_ONCE = 3
UNWATCHED = 5  # seconds until a copy nobody waits for is dropped
PIECE = 128 * 1024
WHOLE = ".whole.mp4"


class HubError(Exception):
    """Something to tell the person looking. Never holds what the library said, which can include the password."""


class Copy:
    """A recording that's still arriving."""

    def __init__(self, path: Path):
        self.path, self.part = path, path.with_suffix(".part")
        self.got, self.size = 0, None  # so far, and in all if the hub said so
        self.done, self.error = False, None
        self.readers = 0
        self.task: asyncio.Task | None = None
        self._news = asyncio.Event()

    def tell(self) -> None:
        self._news.set()
        self._news = asyncio.Event()

    async def news(self) -> None:
        await self._news.wait()

    async def until(self, true: Callable[[], bool]) -> None:
        """Waits, and counts as someone waiting."""
        self.readers += 1
        try:
            while not self.done and not true():
                await self.news()
        finally:
            self.readers -= 1
        if self.error:
            raise self.error

    async def read(self, start: int = 0, end: int | None = None) -> AsyncIterator[bytes]:
        """The bytes from `start` up to `end`, as they come in."""
        self.readers += 1
        try:
            with (self.part if self.part.exists() else self.path).open("rb") as file:
                file.seek(start)
                at = start
                while end is None or at < end:
                    ready = min(self.got, end or self.got) - at
                    if ready > 0:
                        piece = file.read(min(ready, PIECE))
                        at += len(piece)
                        yield piece
                    elif self.error:
                        raise self.error
                    elif self.done:
                        return
                    else:
                        await self.news()
        finally:
            self.readers -= 1


class Clips:
    def __init__(self, folder: Path, address: Callable[[dict], Awaitable[str]]):
        self.folder, self.address = folder, address
        self.copies: dict[str, Copy] = {}
        self._few = asyncio.Semaphore(AT_ONCE)
        self._packing = asyncio.Lock()
        folder.mkdir(parents=True, exist_ok=True)
        for left in folder.glob("*.part"):
            left.unlink(missing_ok=True)

    async def open(self, recording: dict) -> Path | Copy:
        """The whole file when it's here, or else one that's arriving and has begun."""
        path = self.folder / f"{recording['id']}-{recording['ends']}.mp4"
        if path.is_file():
            os.utime(path)
            return path
        if (whole := path.with_suffix(WHOLE)).is_file():
            return whole
        copy = self.copies.get(path.name)
        if not copy:
            for other in list(self.copies.values()):  # someone skipping through shouldn't wait for what they skipped
                if not other.readers:
                    other.task.cancel()
            copy = self.copies[path.name] = Copy(path)
            copy.task = asyncio.create_task(self._fetch(copy, recording))
        await copy.until(lambda: copy.got > 0)
        return copy

    async def whole(self, recording: dict) -> Path | None:
        """One that can be skipped around in, once all of it is here. The hub's own files don't say what is where.
        It's a file of its own, because someone may still be watching the first one."""
        path = self.folder / f"{recording['id']}-{recording['ends']}.mp4"
        whole = path.with_suffix(WHOLE)
        async with self._packing:
            if not whole.is_file():
                if not path.is_file():
                    return None
                part = path.with_suffix(".whole.part")
                try:
                    await asyncio.to_thread(repack, path, part)
                    part.replace(whole)
                    self._trim(whole)
                except (av.FFmpegError, OSError, ValueError) as e:
                    log.info("Repacking a recording: %s", type(e).__name__)
                    part.unlink(missing_ok=True)
                    return path
            os.utime(whole)
            return whole

    async def close(self) -> None:
        tasks = [c.task for c in self.copies.values()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _fetch(self, copy: Copy, recording: dict) -> None:
        watch = asyncio.create_task(self._drop_unwatched(copy))
        try:
            async with self._few, asyncio.timeout(600):
                # the address holds a login, so only the server ever sees it. And the hub signs its own certificate, so
                # there's nothing to check it against
                timeout = aiohttp.ClientTimeout(total=None, sock_connect=10, sock_read=60)
                async with (aiohttp.ClientSession(timeout=timeout) as web,
                            web.get(await self.address(recording), ssl=False, allow_redirects=False) as res):
                    await self._save(res, copy)
            copy.part.replace(copy.path)
            self._trim(copy.path)
        except HubError as e:
            copy.error = e
        except PROBLEMS as e:
            log.info("Copying a recording: %s", type(e).__name__)
            copy.error = HubError("The hub didn’t send this recording. It may have been overwritten.")
        except asyncio.CancelledError:
            copy.error = HubError("Loading this recording was stopped. Open it again.")
        finally:
            watch.cancel()
            copy.part.unlink(missing_ok=True)
            if self.copies.get(copy.path.name) is copy:
                del self.copies[copy.path.name]
            copy.done = True
            copy.tell()

    @staticmethod
    async def _drop_unwatched(copy: Copy) -> None:
        unwatched = 0
        while unwatched < UNWATCHED:
            await asyncio.sleep(1)
            unwatched = 0 if copy.readers else unwatched + 1
        copy.task.cancel()

    @staticmethod
    async def _save(res: aiohttp.ClientResponse, copy: Copy) -> None:
        if res.status != 200:
            raise HubError("The hub no longer has this recording")
        size = res.content_length
        if size and size > LONGEST:
            raise HubError("This recording is too long to play here")
        start = b""
        with copy.part.open("wb", buffering=0) as file:
            async for piece in res.content.iter_any():
                if start is not None:  # enough to see that it's a video, before anyone gets to read it
                    start += piece
                    if len(start) < 64:
                        continue
                    if b"ftyp" not in start[:64]:
                        raise HubError("The hub no longer has this recording")
                    piece, start = start, None
                    copy.size = size
                file.write(piece)
                copy.got += len(piece)
                if copy.got > LONGEST:
                    raise HubError("This recording is too long to play here")
                copy.tell()
            if start is not None:
                raise HubError("The hub no longer has this recording")
        if size and copy.got != size:
            raise HubError("The hub stopped sending this recording")

    def _trim(self, newest: Path) -> None:
        room = KEPT - newest.stat().st_size
        clips = sorted(((f.stat(), f) for f in self.folder.glob("*.mp4") if f != newest), key=lambda c: -c[0].st_mtime)
        for stat, file in clips:
            room -= stat.st_size
            if room < 0:
                file.unlink(missing_ok=True)


def repack(source: Path, target: Path) -> None:
    """The same video and sound, with an index at the start."""
    with av.open(str(source)) as old, av.open(str(target), "w", format="mp4", options={"movflags": "faststart"}) as new:
        streams = {s.index: new.add_stream_from_template(s) for s in old.streams if s.type in ("video", "audio")}
        for s in old.streams.video:
            if s.codec_context.name == "hevc":
                streams[s.index].codec_context.codec_tag = "hvc1"
        for packet in old.demux([s for s in old.streams if s.index in streams]):
            if packet.dts is not None:
                packet.stream = streams[packet.stream.index]
                new.mux(packet)


def wanted(header: str | None) -> tuple[int, int | None] | None:
    """What a Range header asks for: from, and up to. None is everything."""
    found = re.fullmatch(r"bytes=(\d{1,15})-(\d{1,15})?", (header or "").strip())
    if not found or found[0] == "bytes=0-":
        return None
    return int(found[1]), int(found[2]) + 1 if found[2] else None


@contextlib.asynccontextmanager
async def closing(clips: Clips):
    try:
        yield
    finally:
        await clips.close()
