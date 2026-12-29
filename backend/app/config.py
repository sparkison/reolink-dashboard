import os
from pathlib import Path


def on(name: str) -> bool:
    return os.environ.get(name, "false").strip().lower() in ("1", "true", "yes", "on")


DATA_DIR = Path(os.environ.get("DATA_DIR", "./data"))
STATIC_DIR = Path(os.environ.get("STATIC_DIR", Path(__file__).resolve().parent.parent / "static"))
# Asked for before anything is shown. Without one, nothing is.
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
# Lets dash-manager read /api/summary. It sets this itself.
SUMMARY_TOKEN = os.environ.get("SUMMARY_TOKEN", "")
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()

HUB_ADDRESS = os.environ.get("HUB_ADDRESS", "").strip().removeprefix("https://").removeprefix("http://").strip("/")
HUB_USER = os.environ.get("HUB_USER", "").strip() or "admin"
HUB_PASSWORD = os.environ.get("HUB_PASSWORD", "")
try:
    LOW_BATTERY = float(os.environ.get("LOW_BATTERY") or 30)
except ValueError:
    LOW_BATTERY = 30.0
# Whether it opens for requests that came through Cloudflare
ALLOW_AWAY = on("ALLOW_AWAY")
