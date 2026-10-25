#!/bin/bash
# Run SearXNG natively (no Docker) on 127.0.0.1:8888 for the AI's web_search tool.
# Started and stopped by ../run-bolt.sh together with llama-server.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/src"
export SEARXNG_SETTINGS_PATH="$PWD/../config/settings.yml"
# First start: create settings from the template with a fresh secret key
if [[ ! -f $SEARXNG_SETTINGS_PATH ]]; then
    sed "s/CHANGE_ME/$(python3 -c 'import secrets; print(secrets.token_hex(32))')/" \
        ../config/settings.example.yml > "$SEARXNG_SETTINGS_PATH"
    chmod 600 "$SEARXNG_SETTINGS_PATH"
fi
exec ../.venv/bin/python -m searx.webapp
