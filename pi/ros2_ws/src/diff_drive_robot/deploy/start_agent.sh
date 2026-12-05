#!/usr/bin/env bash
set -eo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$here/robot_env.sh"
source "$here/ports.env"
# The ESP32 client is compiled for domain 0. Keep its agent graph private too.
export ROS_DOMAIN_ID=0
# Keep the native agent on the middleware used by its Fast DDS graph backend.
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp
exec ros2 run micro_ros_agent micro_ros_agent serial --dev "$ESP32_PORT" -b 921600 -v4
