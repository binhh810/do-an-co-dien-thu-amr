#!/usr/bin/env bash
set -eo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$here/robot_env.sh"
source "$here/ports.env"
exec ros2 launch diff_drive_bringup sensors.launch.py lidar_port:="$LIDAR_PORT"
