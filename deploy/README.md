# Deploying PaperRoulette

The server keeps the code in `/opt/paperroulette`, a normal git repository.
Deploying is a `git push` from the PC straight to the server over SSH, so the server
never needs access to the (private) GitHub repo, and `.git` is there for `/version`.

| What | Where on the server |
|---|---|
| code + `.git` | `/opt/paperroulette` (owned by the SSH user, so `git push` can write) |
| Python packages | `/opt/paperroulette/.venv` |
| service | `paperroulette.service`, runs as user `paperroulette` on `127.0.0.1:5110` |
| database | `/var/lib/paperroulette/paperroulette.db` (keys, pools, library, request log) |
| settings (optional) | `/etc/paperroulette.env`: `OPENALEX_API_KEY=…`, `RATE_LIMIT=…`, `RATE_WINDOW=…` |
| Nginx | `/etc/nginx/sites-available/paperroulette-api.conf` (`api.` → 5110) |
| web page | `/var/www/html/index.html` (copied from `web/index.html` on each deploy) |

## One-time setup

1. On the server, make an empty repo that accepts pushes into its working copy:

   ```bash
   sudo mkdir -p /opt/paperroulette && sudo chown "$USER": /opt/paperroulette
   git init -b main /opt/paperroulette
   git -C /opt/paperroulette config receive.denyCurrentBranch updateInstead
   ```

2. On the PC, add the server as a remote and push (same user and key you use for `ssh`):

   ```powershell
   git remote add prod ssh://USER@dmytro-harvat.politechlinux.webuniverseua.com/opt/paperroulette
   git push prod main
   ```

3. On the server, install everything (venv, service, Nginx site, web page):

   ```bash
   sudo bash /opt/paperroulette/deploy/setup.sh
   ```

   The course work needs the same `api.` name Lab 6 used. The script disables every enabled
   Nginx site that claims `api.<domain>` (moved to `/root/nginx-disabled-<time>/`, nothing deleted)
   and refuses to reload Nginx if a name conflict remains. The Lab 6 service keeps running on
   port 5106, but nothing routes to it any more.

   To bring Lab 6 back later: move its link back into `/etc/nginx/sites-enabled/`, remove
   `paperroulette-api.conf` from there, `sudo nginx -t`, `sudo systemctl reload nginx`.

4. Create an API key (printed once, keep it):

   ```bash
   sudo -u paperroulette STATE_DIRECTORY=/var/lib/paperroulette /opt/paperroulette/.venv/bin/python -m app.keys create <name>
   ```

## Every update

```powershell
git push prod main
ssh USER@dmytro-harvat.politechlinux.webuniverseua.com "sudo bash /opt/paperroulette/deploy/after-push.sh"
```

`after-push.sh` installs any new packages, copies the web page, restarts the service
and prints `/version`, which should show the commit you just pushed.

## Checking it

```bash
systemctl status paperroulette
journalctl -u paperroulette -f            # live log, one line per request
curl -i https://api.dmytro-harvat.politechlinux.webuniverseua.com/version
```
