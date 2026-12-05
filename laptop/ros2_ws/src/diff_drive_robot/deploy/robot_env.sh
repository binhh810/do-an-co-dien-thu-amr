# Source this file on Pi: source ~/ros2_ws/src/diff_drive_robot/deploy/robot_env.sh
export LC_ALL=C.UTF-8
source /opt/ros/jazzy/setup.bash
if [ -f "$HOME/ros2_ws/install/setup.bash" ]; then
  source "$HOME/ros2_ws/install/setup.bash"
fi
export CMAKE_PREFIX_PATH="$HOME/robot_deps/ydlidar-install:${CMAKE_PREFIX_PATH:-}"
export LD_LIBRARY_PATH="$HOME/robot_deps/ydlidar-install/lib:${LD_LIBRARY_PATH:-}"
# Domain 0 is reserved for the ESP32 bus; Nav2/camera use domain 1.
export ROS_DOMAIN_ID="${ROBOT_ROS_DOMAIN_ID:-1}"
unset ROS_LOCALHOST_ONLY
export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET

# Keep DDS network sends out of the ros2_control update thread.
export RMW_FASTRTPS_PUBLICATION_MODE="${RMW_FASTRTPS_PUBLICATION_MODE:-ASYNCHRONOUS}"

# The native micro-ROS agent uses Fast DDS directly, so the RMW publication
# variable above does not configure its transport. Apply UDP to the agent too.
robot_dds_profile="$HOME/ros2_ws/install/diff_drive_bringup/share/diff_drive_bringup/config/dds_udp.xml"
if [ -z "${FASTRTPS_DEFAULT_PROFILES_FILE:-}" ] && [ -f "$robot_dds_profile" ]; then
  export FASTRTPS_DEFAULT_PROFILES_FILE="$robot_dds_profile"
fi
unset robot_dds_profile

# Prefer Cyclone for the public graph. Private ARM64 packages can be extracted
# without replacing the OS ROS installation (deploy/install_pi_cyclone_runtime.sh).
robot_cyclone_root="$HOME/robot_deps/cyclone-runtime/opt/ros/jazzy"
if [ -f "$robot_cyclone_root/lib/librmw_cyclonedds_cpp.so" ]; then
  export AMENT_PREFIX_PATH="$robot_cyclone_root:${AMENT_PREFIX_PATH:-}"
  export LD_LIBRARY_PATH="$robot_cyclone_root/lib:$robot_cyclone_root/lib/aarch64-linux-gnu:${LD_LIBRARY_PATH:-}"
fi
export RMW_IMPLEMENTATION="${RMW_IMPLEMENTATION:-rmw_cyclonedds_cpp}"
robot_cyclone_profile="$HOME/ros2_ws/install/diff_drive_bringup/share/diff_drive_bringup/config/cyclone_wifi.xml"
if [ -z "${CYCLONEDDS_URI:-}" ] && [ -f "$robot_cyclone_profile" ]; then
  export CYCLONEDDS_URI="file://$robot_cyclone_profile"
fi
unset robot_cyclone_root robot_cyclone_profile
