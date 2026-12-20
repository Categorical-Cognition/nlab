#!/bin/zsh
# Run for this login session, with no system or login configuration changes.
set -eu
cd "${0:A:h}"
job=local.math-codex.nlab
url=http://127.0.0.1:8417/
if ! /bin/launchctl list "$job" >/dev/null 2>&1; then
  if /usr/sbin/lsof -nP -iTCP:8417 -sTCP:LISTEN; then
    echo "Port 8417 is occupied. Leaving the running service alone." >&2
    exit 1
  fi
  if [[ ! -f data/catalog.sqlite || ! -f data/metadata.json || ! -f public/stylesheets/nlab.css ]]; then
    echo "Local snapshot missing. See README.md for setup." >&2
    exit 1
  fi
  /bin/launchctl submit -l "$job" -o "$PWD/data/server.log" -e "$PWD/data/server-errors.log" -- "$(command -v python3)" "$PWD/serve.py"
fi
for attempt in {1..30}; do
  if /usr/bin/curl --noproxy '*' --max-time 2 --fail --silent "${url}nlab/show/HomePage" >/dev/null; then
    echo "Local nLab is ready at $url"
    exit 0
  fi
  sleep 0.2
done
echo "Check $PWD/data/server-errors.log for startup errors." >&2
exit 1
