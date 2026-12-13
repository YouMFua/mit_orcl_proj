#!/usr/bin/env bash
# Create an API key on the server; the key is printed once.
#   sudo bash /opt/paperroulette/deploy/create-key.sh <name>
set -euo pipefail
NAME="${1:?usage: sudo bash create-key.sh <name>}"

# "python -m app.keys" finds the app package through the current folder,
# so it must run from the repo; as the service user, so the database stays its own
cd /opt/paperroulette
exec sudo -u paperroulette STATE_DIRECTORY=/var/lib/paperroulette .venv/bin/python -m app.keys create "$NAME"
