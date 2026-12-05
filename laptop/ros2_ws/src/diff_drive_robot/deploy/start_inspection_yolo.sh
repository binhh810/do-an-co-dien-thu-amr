#!/usr/bin/env bash
set -eo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$here/robot_env.sh"
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
python="$HOME/ros2_ws/robot_deps/yolo-venv/bin/python"
if [ ! -x "$python" ]; then
  echo 'Create robot_deps/yolo-venv and install the pinned requirements in deploy/requirements-yolo.txt' >&2
  exit 1
fi
exec "$python" "$here/../diff_drive_bringup/scripts/inspection_yolo.py" "$@"
