"""Live video. The hub sends it in a form that browsers can't play, so it's packed into MP4 pieces on the way, without
encoding it again: that costs next to nothing. Everyone who watches the same camera shares one connection to the hub."""
import asyncio
import logging
import signal
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable

import av

from .clips import HubError

log = logging.getLogger("reolink-dashboard.live")
# Its messages can hold the address, with the password in it
av.logging.set_level(None)

AT_ONCE = 3        # connections to the hub
UNWATCHED = 3      # seconds until one that nobody watches is closed
BEHIND = 100       # pieces a slow viewer may have waiting before skipping to what's live
START, SILENCE = 20, 10
# measuring the frame rate first would take over a second, and nothing needs it
OPTIONS = {"rtsp_transport": "tcp", "analyzeduration": "3000000", "fpsprobesize": "0"}
PIECES = {"movflags": "frag_keyframe+empty_moov+default_base_moof", "frag_duration": "200000", "flush_packets": "1"}


class _Written:
    """Collects what the packer writes."""

    def __init__(self):
        self.pieces: list[bytes] = []

    def write(self, data) -> int:
        self.pieces.append(bytes(data))
        return len(data)

    def take(self) -> bytes:
        data, self.pieces = b"".join(self.pieces), []
        return data


class Stream:
    """One camera's live video, for everyone who watches it."""

    def __init__(self, url: str):
        self.start, self.type = b"", ""   # what a player needs first, and what it's called
        self.recent: list[bytes] = []     # since the last whole picture, so someone can join in between
        self.viewers: set[asyncio.Queue] = set()
        self.idle_since = time.monotonic()
        self.done, self.error = False, None
        self.begun = asyncio.Event()
        self._stop = threading.Event()
        self._loop = asyncio.get_running_loop()
        threading.Thread(target=self._run, args=(url,), daemon=True, name="live").start()

    def stop(self) -> None:
        self._stop.set()
        self._end(None)

    async def read(self, seconds: float) -> AsyncIterator[bytes]:
        queue: asyncio.Queue = asyncio.Queue()
        for piece in (self.start, *self.recent, *([None] if self.done else [])):
            queue.put_nowait(piece)
        self.viewers.add(queue)
        until = time.monotonic() + seconds
        try:
            while (left := until - time.monotonic()) > 0:
                try:
                    piece = await asyncio.wait_for(queue.get(), left)
                except TimeoutError:
                    return
                if piece is None:
                    return
                yield piece
        finally:
            self.viewers.discard(queue)
            self.idle_since = time.monotonic()

    # --- on the server's loop
    def _begin(self, start: bytes) -> None:
        self.start, self.type = start, media_type(start)
        self.begun.set()

    def _piece(self, piece: bytes, whole: bool) -> None:
        if whole:
            self.recent = []
        self.recent.append(piece)
        for queue in self.viewers:
            if queue.qsize() < BEHIND:
                queue.put_nowait(piece)
                continue
            while not queue.empty():
                queue.get_nowait()
            for recent in self.recent:
                queue.put_nowait(recent)

    def _end(self, error: HubError | None) -> None:
        if self.done:
            return
        self.done, self.error = True, error
        self.begun.set()
        for queue in self.viewers:
            queue.put_nowait(None)

    # --- on its own thread
    def _tell(self, what: Callable, *args) -> None:
        try:
            self._loop.call_soon_threadsafe(what, *args)
        except RuntimeError:  # the server has stopped
            self._stop.set()

    def _run(self, url: str) -> None:
        error = None
        try:
            with av.open(url, options=OPTIONS if url.startswith("rtsp:") else {}, timeout=(START, SILENCE)) as source:
                self._pack(source)
        except ConnectionRefusedError:
            error = HubError("The hub isn’t offering live video. Turn on RTSP in its network settings, "
                             "in the Reolink app.")
        except Exception as e:  # noqa: BLE001 - whatever it is, only its name is safe to log
            log.info("Live video: %s", type(e).__name__)
            error = HubError("The camera didn’t send live video. It may be asleep or out of reach.")
        self._tell(self._end, error)

    def _pack(self, source) -> None:
        video = source.streams.video[0]
        out = _Written()
        with av.open(out, "w", format="mp4", options=PIECES) as target:
            packed = target.add_stream_from_template(video)
            if video.codec_context.name == "hevc":
                packed.codec_context.codec_tag = "hvc1"  # the only kind that Safari plays
            begun = whole = False
            last, shift = 0, 0
            for packet in source.demux(video):
                if self._stop.is_set():
                    return
                if packet.dts is None or not (begun or packet.is_keyframe):
                    continue
                # cameras jump in time, for example once they know what time it is
                step = max(1, round(1 / 15 / packet.time_base))
                if not begun:
                    shift = -packet.dts
                elif not 0 < packet.dts + shift - last < step * 15 * 3:
                    shift = last + step - packet.dts
                packet.pts = max((packet.pts if packet.pts is not None else packet.dts), packet.dts) + shift
                packet.dts = last = packet.dts + shift
                keyframe = packet.is_keyframe
                packet.stream = packed
                target.mux(packet)
                piece = out.take()
                if not begun:
                    begun = whole = True
                    self._tell(self._begin, piece)
                elif piece:  # what came before this packet
                    self._tell(self._piece, piece, whole)
                    whole = keyframe
            if not begun:
                raise EOFError


class Live:
    def __init__(self, address: Callable[[int, str], Awaitable[str]]):
        self.address = address
        self.streams: dict[tuple[int, str], Stream] = {}
        self._opening = asyncio.Lock()
        self._tidying: asyncio.Task | None = None

    async def open(self, camera: int, quality: str) -> Stream:
        """A stream that has begun."""
        async with self._opening:
            stream = self.streams.get((camera, quality))
            if not stream or stream.done:
                self._make_room()
                stream = self.streams[camera, quality] = Stream(await self.address(camera, quality))
            stream.idle_since = time.monotonic() + START  # someone is waiting for it to begin
        if not self._tidying or self._tidying.done():
            self._tidying = asyncio.create_task(self._tidy())
        await stream.begun.wait()
        stream.idle_since = time.monotonic()
        if stream.error or not stream.start:
            raise stream.error or HubError("The live video was stopped. Open it again.")
        return stream

    def _make_room(self) -> None:
        for key, stream in list(self.streams.items()):
            if stream.done:
                del self.streams[key]
        if len(self.streams) < AT_ONCE:
            return
        for key, stream in list(self.streams.items()):
            if not stream.viewers and stream.start:
                stream.stop()
                del self.streams[key]
                return
        raise HubError(f"{AT_ONCE} live videos are already open. Close one first.")

    async def _tidy(self) -> None:
        while self.streams:
            await asyncio.sleep(1)
            for key, stream in list(self.streams.items()):
                if not stream.viewers and time.monotonic() - stream.idle_since > UNWATCHED:
                    stream.stop()
                if stream.done:
                    del self.streams[key]

    def close(self) -> None:
        for stream in self.streams.values():
            stream.stop()

    def close_on_exit(self) -> None:
        """A server that's asked to stop first waits for everything that's still being sent, and this never ends."""
        if threading.current_thread() is not threading.main_thread():
            return
        loop = asyncio.get_running_loop()
        for number in (signal.SIGTERM, signal.SIGINT):
            before = signal.getsignal(number)

            def stop(received, frame, before=before):
                loop.call_soon_threadsafe(self.close)
                if callable(before):
                    before(received, frame)

            if callable(before):
                signal.signal(number, stop)


def media_type(start: bytes) -> str:
    """What browsers call this kind of video, such as avc1.640016. It's all in the first bytes."""
    if (at := start.find(b"avcC")) > 0:
        return f'video/mp4; codecs="avc1.{start[at + 5:at + 8].hex()}"'
    if (at := start.find(b"hvcC")) > 0:
        box = start[at + 5:at + 17]
        space, tier, profile = box[0] >> 6, box[0] >> 5 & 1, box[0] & 31
        fits = int(f"{int.from_bytes(box[1:5], 'big'):032b}"[::-1], 2)
        limits = box[5:11].rstrip(b"\0")
        parts = [f"{['', 'A', 'B', 'C'][space]}{profile}", f"{fits:x}", f"{'H' if tier else 'L'}{box[11]}",
                 *(f"{b:x}" for b in limits)]
        return f'video/mp4; codecs="hvc1.{".".join(parts)}"'
    raise ValueError("Neither H.264 nor H.265")
