#!/usr/bin/env bash
# Start or stop a CARLA 0.9.16 server that cannot freeze the desktop: it runs in the background,
# without a window, and with a limit on how much memory it may take.
#   tools/server.sh start [Low|Epic]     tools/server.sh stop
set -euo pipefail
root=${CARLA_ROOT:-$HOME/CARLA_0.9.16}
unit=carla-knock
systemctl --user stop "$unit" 2>/dev/null || true
systemctl --user reset-failed "$unit" 2>/dev/null || true
[ "${1:-start}" = start ] || exit 0
systemd-run --user --quiet --collect --unit="$unit" -p MemoryHigh="${MEM_HIGH:-10G}" -p MemoryMax="${MEM_MAX:-11G}" -p MemorySwapMax=8G \
    -p WorkingDirectory="$root" --setenv=__NV_PRIME_RENDER_OFFLOAD=1 --setenv='VK_LOADER_DRIVERS_SELECT=*nvidia*' \
    "$root/CarlaUE4.sh" -RenderOffScreen -nosound -carla-rpc-port=2000 -ResX=160 -ResY=90 -quality-level="${2:-Epic}"
for _ in $(seq 180); do
    if (exec 3<>/dev/tcp/127.0.0.1/2000) 2>/dev/null; then echo "CARLA is listening on port 2000"; exit 0; fi
    systemctl --user is-active --quiet "$unit" || { echo "CARLA stopped while starting" >&2; exit 1; }
    sleep 1
done
echo "CARLA did not start within 3 minutes" >&2; exit 1
