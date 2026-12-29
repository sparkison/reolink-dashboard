"""A camera that sends live video over RTSP, like the hub does. Just enough of it for one kind of client."""
import base64
import socket
import struct
import threading
import time

import av


def film(path, codec="libx264", seconds=4, size=(640, 360)) -> str:
    """A made-up video with a whole picture every second."""
    options = {"g": "15", "bf": "0", "preset": "ultrafast"}
    if codec == "libx265":
        options = {"preset": "ultrafast", "x265-params": "keyint=15:bframes=0:log-level=none"}
    with av.open(str(path), "w") as out:
        stream = out.add_stream(codec, rate=15, options=options)
        stream.width, stream.height, stream.pix_fmt = *size, "yuv420p"
        for i in range(seconds * 15):
            frame = av.VideoFrame(*size, "yuv420p")
            for n, plane in enumerate(frame.planes):
                plane.update(bytes([(i * 4 + n * 60) % 256]) * plane.buffer_size)
            frame.pts = i
            out.mux(stream.encode(frame))
        out.mux(stream.encode())
    return str(path)


def parts(data: bytes) -> list[bytes]:
    found, at = [], 0
    while at + 4 <= len(data):
        size = int.from_bytes(data[at:at + 4], "big")
        found.append(data[at + 4:at + 4 + size])
        at += 4 + size
    return found


class FakeCamera:
    """Sends an H.264 film round and round, in real time."""

    def __init__(self, path: str):
        with av.open(path) as film:
            self.pictures = [parts(bytes(p)) for p in film.demux(video=0) if p.dts is not None]
            extra = film.streams.video[0].codec_context.extradata
        size = int.from_bytes(extra[6:8], "big")
        self.sps, self.pps = extra[8:8 + size], extra[11 + size:]
        self.connections, self.open = 0, 0
        self.jump = 0  # how far its clock jumps after a second
        self.server = socket.create_server(("127.0.0.1", 0))
        self.url = f"rtsp://admin:secret-password@127.0.0.1:{self.server.getsockname()[1]}/Preview_01_sub"
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                client, _ = self.server.accept()
            except OSError:
                return
            threading.Thread(target=self._talk, args=(client,), daemon=True).start()

    def _talk(self, client):
        self.connections += 1
        self.open += 1
        try:
            with client, client.makefile("rb") as lines:
                while request := lines.readline().decode():
                    headers = {}
                    while line := lines.readline().decode().strip():
                        name, value = line.split(":", 1)
                        headers[name.lower()] = value.strip()
                    self._answer(client, request.split()[0], headers.get("cseq", "0"))
        except OSError:
            pass
        finally:
            self.open -= 1

    def _answer(self, client, method, number):
        body, more = "", "Session: 1\r\n"
        if method == "DESCRIBE":
            sets = ",".join(base64.b64encode(s).decode() for s in (self.sps, self.pps))
            body = ("v=0\r\no=- 0 0 IN IP4 127.0.0.1\r\ns=x\r\nt=0 0\r\n"
                    "m=video 0 RTP/AVP 96\r\na=rtpmap:96 H264/90000\r\n"
                    f"a=fmtp:96 packetization-mode=1;sprop-parameter-sets={sets}\r\na=control:track1\r\n")
            more = f"Content-Type: application/sdp\r\nContent-Length: {len(body)}\r\n"
        elif method == "SETUP":
            more += "Transport: RTP/AVP/TCP;unicast;interleaved=0-1\r\n"
        elif method == "OPTIONS":
            more = "Public: OPTIONS, DESCRIBE, SETUP, PLAY, TEARDOWN\r\n"
        client.sendall(f"RTSP/1.0 200 OK\r\nCSeq: {number}\r\n{more}\r\n{body}".encode())
        if method == "PLAY":
            self._play(client)

    def _play(self, client):
        count = 0
        for i in range(10 ** 9):
            clock = i * 6000 + 90000 + (self.jump if i > 15 else 0)
            pieces = [p for nal in self.pictures[i % len(self.pictures)] for p in split(nal)]
            for n, piece in enumerate(pieces):
                last = 0x80 if n == len(pieces) - 1 else 0
                packet = struct.pack(">BBHII", 0x80, 96 | last, count & 0xFFFF, clock & 0xFFFFFFFF, 7) + piece
                count += 1
                client.sendall(struct.pack(">cBH", b"$", 0, len(packet)) + packet)
            time.sleep(1 / 15)


def split(nal: bytes, most=1200) -> list[bytes]:
    if len(nal) <= most:
        return [nal]
    kind, body = nal[0], nal[1:]
    cut = [body[i:i + most] for i in range(0, len(body), most)]
    return [bytes([kind & 0x60 | 28, kind & 31 | (0x80 if n == 0 else 0) | (0x40 if n == len(cut) - 1 else 0)]) + c
            for n, c in enumerate(cut)]
