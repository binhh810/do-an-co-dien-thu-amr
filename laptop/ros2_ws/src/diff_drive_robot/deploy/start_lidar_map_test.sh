#!/usr/bin/env bash
# Run on Pi, with lidar plugged into the blue USB port recorded in ports.env.
set -eo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$here/robot_env.sh"
source "$here/ports.env"
if [ ! -e "$LIDAR_PORT" ]; then
  printf 'Khong thay lidar tai %s. Kiem tra USB va ports.env.\n' "$LIDAR_PORT" >&2
  exit 1
fi
# SLAM Toolbox needs consistent scan geometry; this override is only for this test.
exec ros2 run ydlidar_ros2_driver ydlidar_ros2_driver_node --ros-args \
  -r __node:=ydlidar_ros2_driver_node \
  --params-file "$here/../diff_drive_bringup/config/lidar.yaml" \
  -p port:="$LIDAR_PORT" -p fixed_resolution:=true
