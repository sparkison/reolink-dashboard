#!/bin/sh
# Packs the app for dash-manager: scripts/bundle.sh [version]. Build the frontend first (npm run build).
set -eu
cd "$(dirname "$0")/.."
version="${1:-dev-$(date +%Y%m%d%H%M%S)}"
if [ ! -f frontend/dist/index.html ]; then
  echo "Build the frontend first: cd frontend && npm run build" >&2
  exit 1
fi
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
name="$(python3 - "$version" "$work/dash-app.json" <<'PY'
import json, sys
manifest = json.load(open("dash-app.json"))
manifest["version"] = sys.argv[1]
json.dump(manifest, open(sys.argv[2], "w"), indent=2)
print(manifest["id"])
PY
)"
cp backend/requirements.txt "$work/"
cp -R backend/app "$work/app"
cp -R frontend/dist "$work/static"
find "$work" -name __pycache__ -type d -prune -exec rm -rf {} +
# without macOS's extra files
COPYFILE_DISABLE=1 tar -czf "$name-bundle.tar.gz" -C "$work" dash-app.json requirements.txt app static
echo "$name-bundle.tar.gz ($version)"
