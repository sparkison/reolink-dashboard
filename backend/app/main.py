import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config
from .auth import COOKIE, MAX_AGE, Auth
from .clips import Clips, HubError, closing, wanted
from .db import Database
from .events import KEEP_DAYS, Events
from .hub import Hub
from .layout import Layout, arranged, shape
from .live import Live
from .summary import summary

logging.basicConfig(level=config.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("reolink-dashboard")

db = Database(config.DATA_DIR / "reolink-dashboard.db")
auth = Auth(db)
events = Events(db)
hub = Hub(db, events, config.DATA_DIR, config.HUB_ADDRESS, config.HUB_USER, config.HUB_PASSWORD)
clips = Clips(config.DATA_DIR / "clips", hub.clip_address)
live = Live(hub.live_address)
# What a locked-out browser may still ask for: logging in, and the health check
PUBLIC_API = {"/api/auth", "/api/auth/login", "/api/auth/logout", "/api/health"}
LIVE_BATTERY, LIVE_WIRED = 180, 1800  # seconds
NO_STORE = {"Cache-Control": "no-store"}  # so nothing stays behind in a browser that's locked again


@asynccontextmanager
async def lifespan(_app: FastAPI):
    watching = asyncio.create_task(hub.run())
    live.close_on_exit()
    async with closing(clips):
        yield
    live.close()
    watching.cancel()
    with suppress(asyncio.CancelledError):
        await watching


app = FastAPI(title="Reolink Dashboard", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def away(request: Request) -> bool:
    """Whether it came through a Cloudflare tunnel, and those aren't let in."""
    return not config.ALLOW_AWAY and ("cf-ray" in request.headers or "cf-connecting-ip" in request.headers)


@app.middleware("http")
async def locked(request: Request, call_next):
    """No data leaves without the password. Page files hold no data, so they still load."""
    path = request.url.path
    if not path.startswith("/api/") or path in ("/api/health", "/api/auth"):
        return await call_next(request)
    if path == "/api/summary" and auth.is_manager(request):
        return await call_next(request)
    if away(request):
        return JSONResponse({"detail": "The cameras only open at home."}, 403)
    if path not in PUBLIC_API and not auth.authenticated(request):
        return JSONResponse({"detail": "The cameras are locked."}, 401)
    return await call_next(request)


@app.exception_handler(HubError)
async def hub_error(_request: Request, error: HubError):
    return JSONResponse({"detail": str(error)}, 502)


# --- cameras ---------------------------------------------------------------------------
@app.get("/api/status")
def status():
    today = events.between(*hub.span(hub.today()))
    counts = {c: sum(e["camera"] == c for e in today) for c in hub.cameras}
    latest = {e["camera"]: e for e in reversed(today)}
    return {
        "hub": {"state": hub.state, "since": hub.since, **hub.info},
        "today": hub.today(), "keep_days": KEEP_DAYS, "low_battery": config.LOW_BATTERY,
        "cameras": arranged(db, [{
            **c, "shape": shape(hub.picture(c["id"])), "online": c["online"] and hub.state == "online",
            "picture_at": hub.picture_at(c["id"]) or None,
            "events_today": counts[c["id"]], "latest": latest.get(c["id"]),
        } for c in hub.cameras.values()]),
    }


@app.post("/api/hub/retry")
def retry():
    hub.retry()
    return {"ok": True}


def known(camera: int) -> int:
    if camera not in hub.cameras:
        raise HTTPException(404, "There is no such camera")
    return camera


@app.get("/api/cameras/{camera}/picture")
def picture(camera: int):
    file = hub.picture(known(camera))
    if not file.is_file():
        raise HTTPException(404, "No picture yet")
    return FileResponse(file, media_type="image/jpeg", headers=NO_STORE)


@app.post("/api/cameras/{camera}/picture")
async def take_picture(camera: int):
    await hub.take_picture(known(camera))
    return {"picture_at": hub.picture_at(camera)}


@app.put("/api/layout")
def arrange(layout: Layout):
    db.set_setting("layout", layout.model_dump(mode="json"))
    return {"ok": True}


@app.get("/api/cameras/{camera}/live")
async def watch(camera: int, quality: Literal["sub", "main"] = "sub"):
    """Live video that never ends by itself, so it's cut off after a while in case someone forgot it."""
    seconds = LIVE_WIRED if hub.cameras[known(camera)]["battery"] is None else LIVE_BATTERY
    stream = await live.open(camera, quality)
    return StreamingResponse(stream.read(seconds), media_type=stream.type,
                             headers=NO_STORE | {"X-Seconds": str(seconds)})


# --- events ----------------------------------------------------------------------------
@app.get("/api/events")
async def list_events(day: date | None = None):
    today = hub.today()
    day = day or today
    if not today - timedelta(days=KEEP_DAYS) <= day <= today:
        raise HTTPException(422, f"Choose a day in the past {KEEP_DAYS} days")
    complete = await hub.sync(day)
    return {"day": day, "complete": complete, "events": events.between(*hub.span(day))}


def recorded(event: int) -> dict:
    recording = events.recording(event)
    if not recording:
        raise HTTPException(404, "The hub no longer has this recording")
    return recording


@app.get("/api/events/{event}/clip/whole")
async def clip_whole(event: int):
    """Whether all of it is here, so that it can be skipped around in."""
    return {"whole": await clips.whole(recorded(event)) is not None}


@app.get("/api/events/{event}/clip")
async def clip(event: int, request: Request, download: bool = False, whole: bool = False):
    recording = recorded(event)
    file = ((download or whole) and await clips.whole(recording)) or await clips.open(recording)
    how = "attachment" if download else "inline"
    if not isinstance(file, Path):
        headers = NO_STORE | {"Content-Disposition": f'{how}; filename="camera-{event}.mp4"'}
        part = wanted(request.headers.get("range"))
        if not part:
            # without a length or ranges, browsers play what they have instead of looking at the end first
            return StreamingResponse(file.read(), media_type="video/mp4", headers=headers)
        start, end = part[0], min(part[1] or file.size or 0, file.size or 0)
        if start < end:  # Safari asks for a few bytes to hear how long it is, then for the rest
            headers |= {"Content-Range": f"bytes {start}-{end - 1}/{file.size}", "Content-Length": str(end - start),
                        "Accept-Ranges": "bytes"}
            return StreamingResponse(file.read(start, end), 206, headers, "video/mp4")
        await file.until(lambda: False)  # the hub didn't say how long it is, so that's known at the end
        file = file.path
    return FileResponse(file, media_type="video/mp4", headers=NO_STORE, filename=f"camera-{event}.mp4",
                        content_disposition_type=how)


@app.get("/api/summary")
def manager_summary():
    return summary(hub, events)


# --- the lock       ------------------------------------------------------------------------
class PasswordIn(BaseModel):
    password: str


def auth_state(request: Request, authenticated: bool | None = None) -> dict:
    return {"ready": auth.ready, "away": away(request),
            "authenticated": auth.authenticated(request) if authenticated is None else authenticated}


@app.get("/api/auth")
def auth_status(request: Request):
    return auth_state(request)


guessing = asyncio.Lock()


@app.post("/api/auth/login")
async def auth_login(body: PasswordIn, request: Request, response: Response):
    if not auth.ready:
        raise HTTPException(403, "Set a password first")
    async with guessing:  # one at a time, and slowly when wrong
        if not auth.check_password(body.password):
            await asyncio.sleep(1)
            raise HTTPException(401, "Wrong password")
    response.set_cookie(COOKIE, auth.make_token(), max_age=MAX_AGE, httponly=True, samesite="strict")
    return auth_state(request, True)


@app.post("/api/auth/logout")
def auth_logout(request: Request, response: Response):
    response.delete_cookie(COOKIE)
    return auth_state(request, False)


@app.get("/api/health")
def health():
    return {"ok": True}


# --- frontend --------------------------------------------------------------------------
if config.STATIC_DIR.is_dir():
    app.mount("/assets", StaticFiles(directory=config.STATIC_DIR / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        root = config.STATIC_DIR.resolve()
        file = (root / path).resolve()
        if path and file.is_file() and root in file.parents:
            return FileResponse(file)
        return FileResponse(config.STATIC_DIR / "index.html")
else:
    log.info("No frontend build at %s; serving API only", config.STATIC_DIR)
