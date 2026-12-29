import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta

import pytest
from reolink_aio.exceptions import CredentialsInvalidError, LoginError, ReolinkConnectionError
from reolink_aio.typings import VOD_trigger

from app import hub as hub_module
from app.hub import HubError
from app.summary import summary
from tests.fake_hub import now


async def until(true, seconds=3):
    async with asyncio.timeout(seconds):
        while not true():
            await asyncio.sleep(0.01)


@asynccontextmanager
async def running(hub):
    task = asyncio.create_task(hub.run())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def noon(days_ago=0):
    day = now().date() - timedelta(days=days_ago)
    return datetime(day.year, day.month, day.day, 12)


def listed(hub, day):
    return hub.events.between(*hub.span(day))


def test_a_wrong_password_is_tried_once(make_hub, pretend, caplog):
    async def go():
        hub = make_hub("not-it")
        async with running(hub):
            await until(lambda: hub.state == "refused")
            await asyncio.sleep(0.2)
            assert pretend.logins == 1
            with pytest.raises(HubError):
                await hub.take_picture(0)
            hub.retry()  # only when someone asks
            await until(lambda: pretend.logins == 2)
    caplog.set_level(logging.DEBUG)
    asyncio.run(go())
    assert "not-it" not in caplog.text


def test_a_restarting_hub_is_tried_again_soon(make_hub, pretend, monkeypatch, caplog):
    async def refuse(_self):
        raise LoginError("unexpected data")

    async def go(there):
        async def answers(_address):
            return there
        monkeypatch.setattr(hub_module, "answers", answers)
        hub = make_hub()
        async with running(hub):
            await until(lambda: "trying again in" in caplog.text)
    monkeypatch.setattr(pretend, "get_host_data", refuse)
    asyncio.run(go(False))
    assert "trying again in 60 s" in caplog.text
    caplog.clear()
    asyncio.run(go(True))
    assert "trying again in 900 s" in caplog.text


def test_a_password_changed_later_stops_it_too(make_hub, pretend):
    async def go():
        hub = make_hub()
        async with running(hub):
            await until(lambda: hub.state == "online" and hub._synced)
            hub._synced.clear()
            asked = []

            async def refuse(*_a, **_k):
                asked.append(1)
                raise CredentialsInvalidError("no")
            hub.host.request_vod_files = refuse
            assert await hub.sync(hub.today()) is False
            assert hub.state == "refused"
            assert len(asked) <= 2
    asyncio.run(go())


def test_batteries_are_left_alone_until_something_moves(make_hub, pretend):
    async def go():
        hub = make_hub()
        async with running(hub):
            await until(lambda: hub.state == "online" and hub.picture_at(2))
            host = pretend.made[-1]
            assert host.snapshots == [2]  # the doorbell is wired
            host.happen(0, "motion", "people")
            await until(lambda: hub.picture_at(0))
            assert set(hub.cameras[0]["now"]) == {"motion", "person"}
            host.happen(0, "motion")
            await asyncio.sleep(0.05)
            assert host.snapshots == [2, 0]  # not at every change
            host.happen(0)
            assert hub.cameras[0]["now"] == []
        assert host.logged_out
    asyncio.run(go())


def test_recordings_get_their_labels_from_every_source(make_hub, pretend):
    at = noon(1)
    pretend.recordings = [(0, at, 20), (0, at + timedelta(minutes=5), 20), (1, at, 20), (1, at + timedelta(hours=1), 9)]
    pretend.labels = [(0, at + timedelta(seconds=3), VOD_trigger.VEHICLE), (0, at, VOD_trigger.MOTION)]

    async def go():
        hub = make_hub()
        async with running(hub):
            await until(lambda: hub.state == "online")
            day = at.date()
            live = hub._stamp(at) - 4  # a camera records a moment after it notices
            hub.events.detected(1, "person", live, live + 2)
            assert await hub.sync(day)
            assert [(e["camera"], e["starts"] - hub._stamp(at), e["kinds"]) for e in listed(hub, day)] == [
                (1, 3600, []), (0, 300, []), (0, 0, ["vehicle"]), (1, 0, ["person"])]
            # the hub overwrites its oldest, and what is left keeps its id
            before = {e["starts"]: e["id"] for e in listed(hub, day) if e["camera"] == 0}
            pretend.recordings = pretend.recordings[1:]
            hub._synced.clear()
            pretend.no_labels = True
            assert await hub.sync(day)
            left = [e for e in listed(hub, day) if e["camera"] == 0]
            assert [e["id"] for e in left] == [before[hub._stamp(at) + 300]]
    asyncio.run(go())


def test_summary_and_what_is_left_when_the_hub_is_away(make_hub, pretend):
    just = now() - timedelta(seconds=5)

    async def go():
        hub = make_hub()
        async with running(hub):
            await until(lambda: hub.state == "online")
            hub.events.replace(2, *hub.span(hub.today()), [(hub._stamp(just), hub._stamp(just) + 4, "f", "person")])
            told = summary(hub, hub.events)
            assert told["stats"] == [{"label": "Online", "value": "3 of 3"}, {"label": "Events today", "value": "1"},
                                     {"label": "Lowest battery", "value": "22%"}]
            assert [n["id"] for n in told["notices"]] == ["battery-1-2"]
            assert told["recent"] == [{"at": hub._stamp(just), "text": "Person at Front door"}]
            pretend.offline = {1}
            hub._read()
            assert len(summary(hub, hub.events)["notices"]) == 1  # they drop out for a moment now and then
            hub.cameras[1]["offline_since"] -= 700
            assert summary(hub, hub.events)["notices"][0]["text"] == "Back yard is offline"

            async def away():
                raise ReolinkConnectionError("no route, password=hubpw")
            pretend.get_host_data, real = lambda _self: away(), pretend.get_host_data
        again = make_hub()
        try:
            async with running(again):
                await until(lambda: again.state == "offline")
                assert [c["name"] for c in again.cameras.values()] == ["Driveway", "Back yard", "Front door"]
                again.since -= 700
                told = summary(again, again.events)
                assert told["stats"][0]["value"] == "0 of 3"
                assert told["notices"][0]["text"] == "The Reolink hub can’t be reached"
        finally:
            pretend.get_host_data = real
    asyncio.run(go())
