"""The connection to the Reolink hub. It only reads: no settings are changed, and a camera on a battery is only woken
when someone asks for a new picture."""
import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path

from reolink_aio.api import Host
from reolink_aio.enums import VodRequestType
from reolink_aio.exceptions import CredentialsInvalidError, LoginError, ReolinkError
from reolink_aio.typings import VOD_trigger

from .clips import PROBLEMS, HubError
from .db import Database
from .events import Events

log = logging.getLogger("reolink-dashboard.hub")
# Its messages can hold addresses with the password or a login token in them
logging.getLogger("reolink_aio").setLevel(logging.CRITICAL + 1)

POLL = 60
SYNC = 180                # how often today's recordings are looked up without anyone asking
WIRED_PICTURE = 300       # a new picture of a camera that isn't on a battery
MOTION_PICTURE = 120      # at most this often while something moves, when the camera is awake anyway
LOCKED_OUT = 900          # a hub that refuses logins for a while, but not for the password

SEEN = {"people": "person", "person": "person", "face": "person", "vehicle": "vehicle", "dog_cat": "animal",
        "pet": "animal", "package": "package"}
LABELS = {VOD_trigger.DOORBELL: "doorbell", VOD_trigger.PERSON: "person", VOD_trigger.FACE: "person",
          VOD_trigger.VEHICLE: "vehicle", VOD_trigger.ANIMAL: "animal", VOD_trigger.PACKAGE: "package",
          VOD_trigger.MOTION: "motion"}


async def answers(address: str) -> bool:
    """Whether anything is there at all. The library reports a hub that's restarting like one that refuses."""
    try:
        async with asyncio.timeout(5):
            _, writer = await asyncio.open_connection(address, 443)
        writer.close()
        return True
    except OSError:
        return False


async def _refuse(*_args, **_kwargs):
    raise ReolinkError("Settings aren't changed from here")


class Hub:
    def __init__(self, db: Database, events: Events, data: Path, address: str, user: str, password: str):
        self.db, self.events = db, events
        self.address, self.user, self.password = address, user, password
        self.pictures = data / "pictures"
        self.pictures.mkdir(parents=True, exist_ok=True)
        # setup: needs an address and password. refused: the hub doesn't accept them, so it isn't tried again by itself
        self.state = "connecting" if address and password else "setup"
        self.since = int(time.time())
        self.info: dict = {}
        self.tz: tzinfo | None = None
        self.host: Host | None = None
        self.cameras: dict[int, dict] = {
            c["id"]: {**c, "online": False, "now": []} for c in db.get_setting("cameras", [])}
        self._now: dict[int, dict[str, int]] = {}     # what each camera sees right now, and since when
        self._synced: dict[tuple[int, date], float] = {}
        self._locks: dict[object, asyncio.Lock] = {}
        self._few = asyncio.Semaphore(2)              # of the hub's attention
        self._again = asyncio.Event()
        self._tasks: set[asyncio.Task] = set()
        self._labels_failed = 0

    # --- staying connected ---------------------------------------------------------------
    async def run(self) -> None:
        if self.state == "setup":
            return
        wait = 30
        try:
            while True:
                try:
                    await self._connect()
                    wait = 30
                    await self._watch()
                except CredentialsInvalidError:
                    self._set("refused")
                    log.warning("The hub refused the user name or password. Not trying again until asked.")
                except LoginError:
                    self._set("offline")
                    wait = LOCKED_OUT if await answers(self.address) else min(wait * 2, 300)
                    log.warning("Couldn't log in to the hub; trying again in %s s", wait)
                except PROBLEMS as e:
                    self._set("offline")
                    wait = min(wait * 2, 300)
                    log.warning("Lost the hub (%s); trying again in %s s", type(e).__name__, wait)
                except Exception as e:  # noqa: BLE001 - keep watching, whatever a firmware update brings
                    self._set("offline")
                    wait = 300
                    log.error("Something unexpected from the hub (%s)", type(e).__name__)
                await self._disconnect()
                self._again.clear()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._again.wait(), None if self.state == "refused" else wait)
                self._set("connecting")
        finally:
            for task in self._tasks:
                task.cancel()
            await self._disconnect()

    def retry(self) -> None:
        if self.state in ("refused", "offline"):
            self._again.set()

    def _set(self, state: str) -> None:
        if state != self.state:
            self.state, self.since = state, int(time.time())
        if state != "online":
            self._now.clear()
            for camera in self.cameras.values():
                camera["now"] = []

    def _check(self, problem: Exception) -> None:
        """Stops at the first refused password: a few in a row lock the hub's account."""
        if isinstance(problem, CredentialsInvalidError):
            self._set("refused")

    async def _connect(self) -> None:
        # with a port given, it doesn't look for one by opening ports on the hub
        host = Host(self.address, self.user, self.password, port=443, use_https=True)
        host.set_net_port = host.baichuan.set_port_enabled = _refuse
        self.host = host
        await asyncio.wait_for(host.get_host_data(), 90)
        await asyncio.wait_for(host.get_states(wake=False), 60)
        self.tz = host.timezone()
        self._read()
        host.baichuan.register_callback("dashboard", self._happened)
        for camera in host.channels:
            host.baichuan.register_callback("dashboard", self._happened, 33, camera)
        await host.baichuan.subscribe_events()
        self._set("online")
        log.info("Connected to the hub, with %d cameras", len(self.cameras))

    async def _disconnect(self) -> None:
        host, self.host = self.host, None
        if host:
            host.baichuan.unregister_callback("dashboard")
            with contextlib.suppress(Exception):
                await asyncio.wait_for(host.baichuan.unsubscribe_events(), 3)
            with contextlib.suppress(Exception):
                await asyncio.wait_for(host.logout(), 5)

    async def _watch(self) -> None:
        failed, synced, tidied = 0, 0.0, 0.0
        while True:
            now = time.time()
            if now - synced > SYNC:
                synced = now
                days = [self.today()] if self._synced else [self.today(), self.today() - timedelta(days=1)]
                for day in days:
                    await self.sync(day)
            if now - tidied > 86400:
                tidied = now
                self.events.tidy(int(now))
            for camera in list(self.cameras.values()):
                wired = camera["battery"] is None and camera["online"]
                if wired and now - self.picture_at(camera["id"]) > WIRED_PICTURE:
                    with contextlib.suppress(HubError):
                        await self.take_picture(camera["id"])
            await asyncio.sleep(POLL)
            if self.state == "refused":
                raise CredentialsInvalidError("The password was changed")
            if self.host.new_devices and time.time() - self.since > 600:
                log.info("The hub's cameras changed; connecting again")
                return
            try:
                await asyncio.wait_for(self.host.get_states(wake=False), 45)
                await asyncio.wait_for(self.host.baichuan.check_subscribe_events(), 20)
                failed = 0
            except CredentialsInvalidError:
                raise
            except PROBLEMS:
                failed += 1
                if failed == 3:
                    raise
                continue
            self._read()
            self._happened()

    # --- cameras -------------------------------------------------------------------------
    def _read(self) -> None:
        host, now = self.host, int(time.time())
        cameras = {}
        for c in host.channels:
            before = self.cameras.get(c, {})
            online = host.camera_online(c)
            battery = host.battery_percentage(c) if host.supported(c, "battery") else None
            cameras[c] = {
                "id": c, "name": host.camera_name(c) or f"Camera {c + 1}", "model": host.camera_model(c) or "",
                "doorbell": bool(host.is_doorbell(c)), "online": online,
                # an offline camera's battery is what it was
                "battery": before.get("battery") if battery is None and not online else battery,
                "charging": bool(battery is not None and host.battery_status(c) == 1),
                "offline_since": None if online else before.get("offline_since") or now,
                "now": before.get("now", []) if online else [],
            }
        self.cameras = cameras
        self.info = {
            "model": host.model or "Reolink",
            "storage": [{"used": round(host.hdd_storage(i)), "available": bool(host.hdd_available(i))}
                        for i in host.hdd_list],
        }
        self.db.set_setting("cameras", list(cameras.values()))

    def _happened(self) -> None:
        """The hub said something: compare what each camera sees with what it saw."""
        host = self.host
        if host is None:
            return
        now = int(time.time())
        for c, camera in self.cameras.items():
            seen = {SEEN[t] for t in host.ai_supported_types(c) if t in SEEN and host.ai_detected(t, c)}
            if host.motion_detected(c):
                seen.add("motion")
            if camera["doorbell"] and host.visitor_detected(c):
                seen.add("doorbell")
            before = self._now.setdefault(c, {})
            for kind in seen - before.keys():
                before[kind] = now
                self.events.detected(c, kind, now)
            for kind in before.keys() - seen:
                self.events.detected(c, kind, before.pop(kind), now)
            camera["now"] = list(before)
            wait = 10 if "doorbell" in seen else MOTION_PICTURE
            if seen and now - self.picture_at(c) > wait and not self._lock(("picture", c)).locked():
                self._start(self._picture_while_awake(c))

    async def _picture_while_awake(self, camera: int) -> None:
        with contextlib.suppress(HubError):
            await self.take_picture(camera)

    def _start(self, job: Awaitable) -> None:
        task = asyncio.ensure_future(job)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _lock(self, name: object) -> asyncio.Lock:
        return self._locks.setdefault(name, asyncio.Lock())

    def _connected(self) -> Host:
        if self.state != "online" or self.host is None:
            raise HubError("The hub can’t be reached right now")
        return self.host

    # --- pictures ------------------------------------------------------------------------
    def picture(self, camera: int) -> Path:
        return self.pictures / f"{camera}.jpg"

    def picture_at(self, camera: int) -> int:
        try:
            return int(self.picture(camera).stat().st_mtime)
        except OSError:
            return 0

    async def take_picture(self, camera: int) -> None:
        """Wakes the camera if it's asleep."""
        host = self._connected()
        async with self._lock(("picture", camera)):
            if time.time() - self.picture_at(camera) < 3:  # two people asked
                return
            try:
                async with asyncio.timeout(40):
                    picture = await host.get_snapshot(camera, stream="sub")
            except PROBLEMS as e:
                self._check(e)
                raise HubError("The camera didn’t send a picture. It may be asleep or out of reach.") from e
            if not picture or not picture.startswith(b"\xff\xd8"):
                raise HubError("The camera didn’t send a picture. It may be asleep or out of reach.")
            part = self.pictures / f"{camera}.part"
            part.write_bytes(picture)
            part.replace(self.picture(camera))

    async def live_address(self, camera: int, quality: str) -> str:
        """Where its live video is. This holds the password, so it's only for the server."""
        host = self._connected()
        if not self.cameras[camera]["online"]:
            raise HubError("This camera is offline")
        try:
            async with asyncio.timeout(20):
                url = await host.get_rtsp_stream_source(camera, stream=quality, check=False)
        except PROBLEMS as e:
            self._check(e)
            raise HubError("The hub didn’t answer. Try again in a moment.") from None
        if not url:
            raise HubError("The hub doesn’t offer live video for this camera")
        return url

    # --- recordings ----------------------------------------------------------------------
    def today(self) -> date:
        return datetime.now(self.tz).date()

    def span(self, day: date) -> tuple[int, int]:
        """A day on the hub's clock."""
        return tuple(self._stamp(datetime(d.year, d.month, d.day)) for d in (day, day + timedelta(days=1)))

    def _stamp(self, when: datetime) -> int:
        return int((when.replace(tzinfo=self.tz) if when.tzinfo is None and self.tz else when).timestamp())

    async def sync(self, day: date) -> bool:
        """Looks up a day's recordings. Whether the hub answered for every camera."""
        if self.state != "online":
            return False
        return all(await asyncio.gather(*(self._sync(c, day) for c in list(self.cameras))))

    async def _sync(self, camera: int, day: date) -> bool:
        async with self._lock(("sync", camera, day)), self._few:
            fresh = 45 if day >= self.today() else 600
            if time.monotonic() - self._synced.get((camera, day), -fresh) < fresh:
                return True
            host = self.host
            if host is None or self.state != "online":
                return False
            start = datetime(day.year, day.month, day.day)
            end = start + timedelta(days=1, seconds=-1)
            try:
                async with asyncio.timeout(40):
                    _, files = await host.request_vod_files(camera, start, end, stream="sub")
            except PROBLEMS as e:
                self._check(e)
                log.info("Couldn't list camera %d's recordings (%s)", camera, type(e).__name__)
                return False
            self.events.replace(camera, *self.span(day), [
                (self._stamp(f.start_time), self._stamp(f.end_time), f.file_name, ",".join(sorted(kinds(f.triggers))))
                for f in files])
            await self._sync_labels(host, camera, start, end)
            if len(self._synced) > 500:
                self._synced.clear()
            self._synced[camera, day] = time.monotonic()
            return True

    async def _sync_labels(self, host: Host, camera: int, start: datetime, end: datetime) -> None:
        """The hub's own list of what was recognised when. Not every firmware has it."""
        if self._labels_failed >= 5:
            return
        try:
            async with asyncio.timeout(30):
                _, by_label = await host.baichuan.search_vod_type(camera, start, end, "sub")
        except PROBLEMS as e:
            self._labels_failed += 1
            log.info("The hub didn't say what camera %d recognised (%s)", camera, type(e).__name__)
            return
        self._labels_failed = 0
        for label, seen in by_label.items():
            if label in LABELS:
                for s in seen:
                    self.events.detected(camera, LABELS[label], self._stamp(s.start_time), self._stamp(s.end_time))

    async def clip_address(self, recording: dict) -> str:
        """Where the hub has it. This holds a login, so it's only for the server."""
        try:
            async with asyncio.timeout(30):
                _, url = await self._connected().get_vod_source(
                    recording["camera"], recording["file"], "sub", VodRequestType.DOWNLOAD)
        except CredentialsInvalidError as e:
            self._check(e)
            raise HubError("The hub didn’t accept the password") from None
        return url


def kinds(triggers: VOD_trigger) -> set[str]:
    return {name for label, name in LABELS.items() if label in triggers}
