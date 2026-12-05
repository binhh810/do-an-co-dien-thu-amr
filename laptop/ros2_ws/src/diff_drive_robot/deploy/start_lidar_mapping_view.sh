#!/usr/bin/env bash
# Run on laptop. Starts SLAM, fixed test TF and RViz; never saves a map.
set -eo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$here/robot_env.sh"
exec ros2 launch "$here/lidar_map_test.launch.py"
