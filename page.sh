#!/usr/bin/env bash
# Show the project page in the browser, starting its local server first if it isn't running.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
url=http://127.0.0.1:8790/
if ! curl -s -o /dev/null "$url"; then
    systemd-run --user --quiet --collect --unit=knock-page python3 "$here/tools/serve.py" 8790
    until curl -s -o /dev/null "$url"; do sleep 0.3; done
fi
[ "${1:-}" = "--no-open" ] || xdg-open "$url"
