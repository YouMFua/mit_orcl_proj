# Deploying PaperRoulette

The server keeps a clone of this GitHub repo in `/opt/paperroulette` and updates it with `git pull`.
Because it is a real clone, `.git` is there and `/version` shows the deployed commit.

| What | Where on the server |
|---|---|
| code + `.git` | `/opt/paperroulette` (cloned from GitHub, owned by root) |
| Python packages | `/opt/paperroulette/.venv` |
| service | `paperroulette.service`, runs as user `paperroulette` on `127.0.0.1:5110` |
| database | `/var/lib/paperroulette/paperroulette.db` (keys, pools, library, request log) |
| settings (optional) | `/etc/paperroulette.env`: `OPENALEX_API_KEY=…`, `RATE_LIMIT=…`, `RATE_WINDOW=…` |
| Nginx | `/etc/nginx/sites-available/paperroulette-api.conf` (`api.` → 5110) |
| web page | `/var/www/html/index.html` (copied from `web/index.html` on each deploy) |

The service user can read the code but not change it. Git refuses to run for a user who
doesn't own the repo, so the app reads the commit straight from `.git` (see `app/version.py`).

## One-time setup

1. Clone the repo:

   ```bash
   sudo git clone https://github.com/YouMFua/mit_orcl_proj.git /opt/paperroulette
   ```

2. Install everything (venv, service, Nginx site, web page):

   ```bash
   sudo bash /opt/paperroulette/deploy/setup.sh
   ```

   The course work needs the same `api.` name Lab 6 used. The script disables every enabled
   Nginx site that claims `api.<domain>` (moved to `/root/nginx-disabled-<time>/`, nothing deleted)
   and refuses to reload Nginx if a name conflict remains. A site that serves `api.` together with
   other names is not touched; the script stops and asks you to edit it by hand. The Lab 6 service
   keeps running on port 5106, but nothing routes to it any more.

   To bring Lab 6 back later: move its link back into `/etc/nginx/sites-enabled/`, remove
   `paperroulette-api.conf` from there, `sudo nginx -t`, `sudo systemctl reload nginx`.

3. Create an API key (printed once, keep it):

   ```bash
   sudo bash /opt/paperroulette/deploy/keys.sh create <name>
   ```

## Managing keys

```bash
sudo bash /opt/paperroulette/deploy/keys.sh create <name>     # new key, printed once
sudo bash /opt/paperroulette/deploy/keys.sh list              # ids, names, active or revoked
sudo bash /opt/paperroulette/deploy/keys.sh revoke <id|name>  # ban: requests get 403
sudo bash /opt/paperroulette/deploy/keys.sh restore <id|name> # undo
```

Revoking takes effect on the next request, no restart needed. The key's library, follows and
log rows are kept, so a restore brings everything back. If two keys share a name, use the id.

## Every update

Push to GitHub from the PC as usual, then on the server:

```bash
sudo bash /opt/paperroulette/deploy/update.sh
```

It pulls, installs any new packages, copies the web page, restarts the service, and prints
the commit `/version` reports next to the commit that was pulled. They should match.

## Checking it

```bash
systemctl status paperroulette
journalctl -u paperroulette -f            # live log, one line per request
curl -i https://api.dmytro-harvat.politechlinux.webuniverseua.com/version
```
