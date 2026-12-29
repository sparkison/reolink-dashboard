"""What dash-manager shows on its page: words and numbers, never pictures."""
import time

from . import config
from .events import Events
from .hub import Hub

OFFLINE_FOR = 600  # a camera on a battery drops out for a moment now and then
WORDS = {"doorbell": "Someone rang", "person": "Person", "vehicle": "Vehicle", "animal": "Animal",
         "package": "Package"}


def summary(hub: Hub, events: Events) -> dict:
    now = int(time.time())
    cameras = list(hub.cameras.values())
    today = events.between(*hub.span(hub.today()))
    batteries = [c for c in cameras if c["battery"] is not None]
    stats = []
    if cameras:
        online = sum(c["online"] for c in cameras) if hub.state == "online" else 0
        stats = [{"label": "Online", "value": f"{online} of {len(cameras)}"},
                 {"label": "Events today", "value": str(len(today))}]
        if batteries:
            stats.append({"label": "Lowest battery", "value": f"{min(c['battery'] for c in batteries)}%"})
    return {"stats": stats, "notices": notices(hub, cameras, batteries, now)[:20], "recent": recent(cameras, today)}


def notices(hub: Hub, cameras: list[dict], batteries: list[dict], now: int) -> list[dict]:
    def warn(id_: str, text: str) -> dict:
        return {"id": id_, "level": "warning", "text": text}

    if not config.ADMIN_PASSWORD:
        return [warn("password", "Give it a password in dash-manager. Until then it shows nothing.")]
    if hub.state == "setup":
        return [{"id": "setup", "level": "info", "text": "Add the hub’s address and password in its settings"}]
    if hub.state == "refused":
        return [warn(f"refused-{hub.since}", "The Reolink hub didn’t accept the user name or password")]
    if hub.state != "online":
        return [warn(f"hub-{hub.since}", "The Reolink hub can’t be reached")] if now - hub.since > OFFLINE_FOR else []
    found = [warn(f"offline-{c['id']}-{c['offline_since']}", f"{c['name']} is offline")
             for c in cameras if not c["online"] and now - (c["offline_since"] or now) > OFFLINE_FOR]
    # a new notice for every 10% further down
    found += [warn(f"battery-{c['id']}-{c['battery'] // 10}", f"{c['name']}’s battery is at {c['battery']}%")
              for c in batteries if c["battery"] < config.LOW_BATTERY]
    if any(not s["available"] for s in hub.info.get("storage", [])):
        found.append(warn("storage", "The hub can’t use one of its storage cards"))
    return found


def recent(cameras: list[dict], today: list[dict]) -> list[dict]:
    names = {c["id"]: c["name"] for c in cameras}
    found, said = [], set()
    for e in today:
        kind = e["kinds"][0] if e["kinds"] else "motion"
        once = (e["camera"], kind, e["starts"] // 3600)  # a busy street would fill the list
        if kind in WORDS and e["camera"] in names and once not in said:
            said.add(once)
            found.append({"at": e["starts"], "text": f"{WORDS[kind]} at {names[e['camera']]}"})
    return found[:5]
