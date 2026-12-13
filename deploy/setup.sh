#!/usr/bin/env bash
# One-time server setup, after cloning the repo to /opt/paperroulette:
#   sudo git clone https://github.com/YouMFua/mit_orcl_proj.git /opt/paperroulette
#   sudo bash /opt/paperroulette/deploy/setup.sh
set -euo pipefail

APP=/opt/paperroulette
[ -d "$APP/.git" ] || { echo "clone the repo to $APP first (see the top of this file)"; exit 1; }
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
# Any other enabled site that also claims api.$DOMAIN (Lab 6 used the same name) must go,
# whatever its file is called: with two, nginx only warns and the alphabetically first wins.
BACKUP=/root/nginx-disabled-$(date +%Y%m%d-%H%M%S)
for f in "$ENABLED"/*; do
    [ "$(basename "$f")" = "paperroulette-api.conf" ] && continue
    if grep -Eq "server_name[^;]*[[:space:]]api\.$DOMAIN([[:space:];]|$)" "$f"; then
        # names on its server_name lines other than api.$DOMAIN: then it serves something else too
        OTHERS=$(grep -Eo "server_name[^;]*" "$f" | sed 's/server_name//' | tr -s ' \t' '\n' | grep -v "^api\.$DOMAIN$" | grep -v '^$' || true)
        if [ -n "$OTHERS" ]; then
            echo "$(basename "$f") serves api.$DOMAIN AND: $OTHERS"
            echo "Not touching it automatically. Remove api.$DOMAIN from its server_name by hand, then run this again."
            exit 1
        fi
        mkdir -p "$BACKUP"
        mv "$f" "$BACKUP/"
        echo "disabled $(basename "$f") (moved to $BACKUP, the file in sites-available is untouched)"
    fi
done
cp "$APP/deploy/api.nginx.conf" "$SITES/paperroulette-api.conf"
ln -sf "$SITES/paperroulette-api.conf" "$ENABLED/paperroulette-api.conf"

CHECK=$(nginx -t 2>&1) || { echo "$CHECK"; echo "nginx -t failed, NOT reloading"; exit 1; }
if echo "$CHECK" | grep -q "conflicting server name"; then
    echo "$CHECK"
    echo "nginx still sees two sites with the same name (see above), NOT reloading"
    exit 1
fi
systemctl reload nginx
sleep 1
curl -fsS "https://api.$DOMAIN/health" --resolve "api.$DOMAIN:443:127.0.0.1" && echo "  <- api.$DOMAIN answers from PaperRoulette"

echo "== web page on the main domain"
[ -f /var/www/html/index.html.lab6.bak ] || cp /var/www/html/index.html /var/www/html/index.html.lab6.bak
cp "$APP/web/index.html" /var/www/html/index.html

echo "== done. Create an API key with:"
echo "   sudo -u paperroulette STATE_DIRECTORY=/var/lib/paperroulette $APP/.venv/bin/python -m app.keys create <name>"
