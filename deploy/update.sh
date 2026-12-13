#!/usr/bin/env bash
# Deploy the latest code from GitHub. Run on the server:
#   sudo bash /opt/paperroulette/deploy/update.sh
set -euo pipefail
APP=/opt/paperroulette

git -C "$APP" pull --ff-only
"$APP/.venv/bin/pip" install -q -r "$APP/requirements.txt"
cp "$APP/web/index.html" /var/www/html/index.html
systemctl restart paperroulette
sleep 2
echo "running: $(curl -fsS http://127.0.0.1:5110/version)"
echo "pulled:  $(git -C "$APP" rev-parse --short HEAD)"
