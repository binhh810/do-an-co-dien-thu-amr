#!/usr/bin/env bash
# Laptop helper; SSH alias/key are configured in ~/.ssh/config.
set -eo pipefail
if ! ssh -o BatchMode=yes -o ConnectTimeout=10 pi-robot \
  'test -d /home/binhh/ros2_ws && test -f /home/binhh/robot_deps/ros2_ws.code-workspace'; then
  printf 'Khong ket noi duoc Pi. Kiem tra nguon Pi, LAN va ten raspberrypi.local.\n' >&2
  exit 1
fi
exec code --new-window --remote ssh-remote+pi-robot \
  /home/binhh/robot_deps/ros2_ws.code-workspace
