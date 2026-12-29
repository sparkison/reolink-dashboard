"""Stands in for reolink_aio's Host, with made-up cameras."""
import time
from datetime import datetime, timedelta, timezone

from reolink_aio.exceptions import CredentialsInvalidError, ReolinkError
from reolink_aio.typings import VOD_file, VOD_trigger
from reolink_aio.utils import datetime_to_reolink_time

ZONE = timezone(timedelta(hours=-7))
JPEG = b"\xff\xd8 a picture"
NAMES = ["Driveway", "Back yard", "Front door"]


class Baichuan:
    def __init__(self, host):
        self.host, self.callbacks = host, []

    def register_callback(self, _id, callback, *_where):
        self.callbacks.append(callback)

    def unregister_callback(self, _id):
        self.callbacks.clear()

    async def subscribe_events(self): ...
    async def check_subscribe_events(self): ...
    async def unsubscribe_events(self): ...

    async def search_vod_type(self, channel, start, end, _stream):
        if self.host.no_labels:
            raise ReolinkError("not on this firmware")
        return {}, {t: [vod(at, 5) for c, at, trigger in self.host.labels if c == channel and trigger == t
                        and start <= at <= end] for t in VOD_trigger}


def vod(at: datetime, seconds: int, name: str | None = None) -> VOD_file:
    return VOD_file({"type": "sub", "StartTime": datetime_to_reolink_time(at), "size": 1,
                     "EndTime": datetime_to_reolink_time(at + timedelta(seconds=seconds)),
                     "PlaybackTime": datetime_to_reolink_time(at), "name": name or f"{at:%Y%m%d%H%M%S}"})


class FakeHost:
    right_password = "hubpw"
    logins = 0
    made: "list[FakeHost]" = []
    recordings: list[tuple[int, datetime, int]] = []  # camera, start on the hub's clock, seconds
    labels: list[tuple[int, datetime, VOD_trigger]] = []
    batteries = {0: 80, 1: 22}
    offline: set[int] = set()
    no_labels = False
    clip_url = ""
    hdd_list, model, new_devices = [0], "Pretend Hub", False

    def __init__(self, address, user, password, port, use_https):
        assert port and use_https is not None  # otherwise the real one tries opening ports on the hub
        self.password, self.baichuan, self.channels = password, Baichuan(self), [0, 1, 2]
        self.seen: dict[int, set[str]] = {}
        self.snapshots: list[int] = []
        self.logged_out = False
        FakeHost.made.append(self)

    async def get_host_data(self):
        FakeHost.logins += 1
        if self.password != self.right_password:
            raise CredentialsInvalidError(f"wrong: {self.password}")

    async def get_states(self, wake=True):
        assert wake is False, "that would wake the cameras"

    async def logout(self):
        self.logged_out = True

    def happen(self, camera, *what):
        self.seen[camera] = set(what)
        for callback in self.baichuan.callbacks:
            callback()

    def timezone(self): return ZONE
    def camera_name(self, c): return NAMES[c]
    def camera_model(self, c): return "Pretend Cam"
    def camera_online(self, c): return c not in self.offline
    def is_doorbell(self, c): return c == 2
    def supported(self, c, _what): return c in self.batteries
    def battery_percentage(self, c): return self.batteries.get(c)
    def battery_status(self, c): return 1 if c == 0 else 0
    def ai_supported_types(self, _c): return ["people", "vehicle", "dog_cat"]
    def ai_detected(self, kind, c): return kind in self.seen.get(c, ())
    def motion_detected(self, c): return "motion" in self.seen.get(c, ())
    def visitor_detected(self, c): return "visitor" in self.seen.get(c, ())
    def hdd_storage(self, _i): return 97.7
    def hdd_available(self, _i): return True

    async def get_snapshot(self, c, stream):
        assert stream == "sub"
        self.snapshots.append(c)
        return JPEG

    async def request_vod_files(self, c, start, end, stream):
        return [], [vod(at, seconds) for camera, at, seconds in self.recordings if camera == c and start <= at <= end]

    async def get_vod_source(self, c, name, stream, _kind):
        return "video/mp4", f"{self.clip_url}?source={name}&token=secret-token"


def now() -> datetime:
    return datetime.fromtimestamp(int(time.time()), ZONE).replace(tzinfo=None)
