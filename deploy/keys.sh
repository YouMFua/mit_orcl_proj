#!/usr/bin/env bash
# Manage API keys on the server:
#   sudo bash /opt/paperroulette/deploy/keys.sh create <name>     new key, printed once
#   sudo bash /opt/paperroulette/deploy/keys.sh list
#   sudo bash /opt/paperroulette/deploy/keys.sh revoke <id|name>  ban (data is kept)
#   sudo bash /opt/paperroulette/deploy/keys.sh restore <id|name>
set -euo pipefail

# "python -m app.keys" finds the app package through the current folder,
# so it must run from the repo; as the service user, so the database stays its own
cd /opt/paperroulette
exec sudo -u paperroulette STATE_DIRECTORY=/var/lib/paperroulette .venv/bin/python -m app.keys "$@"
