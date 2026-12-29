<h1><img src="frontend/public/favicon.svg" alt="" width="40" align="top"> Reolink Dashboard</h1>

A self-hosted page for the cameras on a Reolink Home Hub: live video, their latest pictures, what they saw, and the recordings, straight from the hub. No cloud account needed.

- **Cameras:** the latest picture, battery and status of each, and what it's seeing right now.
- **Live video:** in normal or HD quality, without sound.
- **Zoom:** draw a box around something, scroll or pinch, in live video and recordings.
- **Your arrangement:** drag the cameras into any order and make some wider. Rows are always filled.
- **Events:** people, vehicles, animals, the doorbell and motion, by day and camera. Select one to play or download its recording.
- **Easy on batteries:** a camera on a battery is only asked for a picture while motion has it awake, or when you press its button. Its live video pauses after 3 minutes.
- **Read-only:** it never changes a setting on the hub or the cameras.
- **Private:** nothing is shown without a password, and by default nothing opens through a Cloudflare tunnel.

It was made for the Reolink Home Hub and isn't affiliated with Reolink.

## Run it

You need [Docker](https://docs.docker.com/get-docker/). Next to `docker-compose.yml`, make a file called `.env`:

```sh
ADMIN_PASSWORD=choose-one
HUB_ADDRESS=192.168.1.20
HUB_PASSWORD=the-one-from-the-reolink-app
```

```sh
docker compose up -d
```

Open `http://<your-server>:7230`. Everything is stored in `./data`.

| Variable | Default | |
|---|---|---|
| `ADMIN_PASSWORD` | *(none)* | Asked for before anything is shown. Without one, nothing is |
| `HUB_ADDRESS` | *(none)* | The hub's address on your network |
| `HUB_USER` | `admin` | Has to be an administrator of the hub |
| `HUB_PASSWORD` | *(none)* | Stays on your server |
| `LOW_BATTERY` | `30` | Warn when a battery is below this, in % |
| `ALLOW_AWAY` | `false` | Also open for requests that come through Cloudflare |
| `PORT` | `7230` | Port to open it on, if another app has that one |
| `TZ` | `America/Denver` | Time zone |

The hub needs HTTPS turned on, on port 443, under its network settings in the Reolink app. Live video also needs RTSP, on port 554.

It's meant for a home network. Don't expose it to the internet without authentication in front, such as Cloudflare Access.

## In dash-manager

[dash-manager](https://github.com/sparkison/dash-manager) runs it alongside your other dashboards. Paste `https://github.com/sparkison/reolink-dashboard` under **Add an app**, then give it a password and the hub's address in its **Settings**. Its card shows how many cameras are online, today's events and the lowest battery, and warns about a camera that's offline or low.

## How it works

- **If the hub refuses the password**, it isn't tried again until you press **Try again** or change it, because several wrong ones in a row can lock the hub's account.
- **Labels** such as Person come from the hub's live alerts, from when you install this, and from the hub's own list where its firmware has one. Other recordings say Motion.
- **Recordings** play in the lower quality, which most browsers can show, and start while the rest is still coming from the hub. You can skip around once all of it is here. Those you watched stay in `data/clips`, up to 500 MB in all, and the oldest are removed first. That folder is safe to delete.
- **Live video** isn't encoded again, only repackaged for browsers, so it takes little of your server. Up to three cameras can be open at once, and everyone who watches the same one shares a connection to the hub. HD needs a browser that plays H.265 for most battery cameras. On an iPhone it needs iOS 17.1.
- **`data` is private:** it holds the cameras' latest pictures and those clips.
- **The list of events** goes back 90 days. The hub overwrites its oldest recordings when it's full, so those can't be played.

## Development

```sh
cd backend && uv venv --seed --python 3.12 .venv && .venv/bin/pip install -r requirements-dev.txt
DATA_DIR=../data ADMIN_PASSWORD=password HUB_ADDRESS=... .venv/bin/uvicorn app.main:app --reload --port 7230   # API on :7230

cd frontend && npm install && npm run dev   # app on :5173, using that API
```

Without [uv](https://docs.astral.sh/uv/), use `python3.12 -m venv .venv` instead. The tests use a pretend hub, in `backend/tests/fake_hub.py`.

Checks: `ruff check` in the root, `pytest` in `backend`, and `npm run lint` and `npm run build` in `frontend`.

Push a version tag, such as `v1.0.0`, to make a release that dash-manager can install.

## License

[MIT](LICENSE) © 2026 [sparkison](https://github.com/sparkison)
