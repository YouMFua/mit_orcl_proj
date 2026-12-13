#!/usr/bin/env bash
# Runs on the server after every "git push prod main":
#   sudo bash /opt/paperroulette/deploy/after-push.sh
set -euo pipefail
APP=/opt/paperroulette

"$APP/.venv/bin/pip" install -q -r "$APP/requirements.txt"
cp "$APP/web/index.html" /var/www/html/index.html
systemctl restart paperroulette
sleep 2
curl -fsS http://127.0.0.1:5110/version && echo
