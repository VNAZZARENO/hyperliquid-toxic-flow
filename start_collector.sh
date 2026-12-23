#!/bin/bash
# Starts (or restarts after a reboot) the public recorder. It stops by itself at the date stored in data/live/deadline.
D="$(cd "$(dirname "$0")" && pwd)"
systemctl --user reset-failed toxic-flow-collector 2>/dev/null
exec systemd-run --user --unit=toxic-flow-collector -p MemoryMax=400M -p CPUWeight=20 -p RuntimeMaxSec=432000 -p Restart=on-failure -p RestartSec=10 \
  -p WorkingDirectory="$D" "$D/.venv/bin/python" -u "$D/collector.py"
