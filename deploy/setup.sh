#!/usr/bin/env bash
# One-time server setup. Run on the server from the repo folder:
#   sudo bash /opt/paperroulette/deploy/setup.sh
set -euo pipefail

APP=/opt/paperroulette
DOMAIN=dmytro-harvat.politechlinux.webuniverseua.com
SITES=/etc/nginx/sites-available
ENABLED=/etc/nginx/sites-enabled

echo "== port 5110 must be free"
if ss -ltn | grep -q ':5110 '; then echo "port 5110 is taken, change it in the service and nginx files"; exit 1; fi

echo "== packages"
apt-get install -y python3-venv >/dev/null

echo "== service user (no login, no home)"
id paperroulette >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin paperroulette

echo "== python environment"
[ -d "$APP/.venv" ] || python3 -m venv "$APP/.venv"
"$APP/.venv/bin/pip" install -q --upgrade pip
"$APP/.venv/bin/pip" install -q -r "$APP/requirements.txt"

echo "== systemd service"
cp "$APP/deploy/paperroulette.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now paperroulette
sleep 2
curl -fsS http://127.0.0.1:5110/health && echo

echo "== nginx: api.$DOMAIN now goes to PaperRoulette"
# the Lab 6 site used the same api. name; move it aside (kept, not deleted)
if [ -e "$ENABLED/api.$DOMAIN.conf" ]; then
    mv "$ENABLED/api.$DOMAIN.conf" "/root/lab6-api-site-enabled.conf.bak"
    echo "Lab 6 api site disabled (link saved in /root/lab6-api-site-enabled.conf.bak)"
fi
cp "$APP/deploy/api.nginx.conf" "$SITES/paperroulette-api.conf"
ln -sf "$SITES/paperroulette-api.conf" "$ENABLED/paperroulette-api.conf"
nginx -t
systemctl reload nginx

echo "== web page on the main domain"
[ -f /var/www/html/index.html.lab6.bak ] || cp /var/www/html/index.html /var/www/html/index.html.lab6.bak
cp "$APP/web/index.html" /var/www/html/index.html

echo "== done. Create an API key with:"
echo "   sudo -u paperroulette STATE_DIRECTORY=/var/lib/paperroulette $APP/.venv/bin/python -m app.keys create <name>"
