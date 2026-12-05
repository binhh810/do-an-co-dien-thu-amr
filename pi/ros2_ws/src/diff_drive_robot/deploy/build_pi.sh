#!/usr/bin/env bash
set -eo pipefail
export LC_ALL=C.UTF-8
export CMAKE_BUILD_PARALLEL_LEVEL=2
export MAKEFLAGS=-j2
if pgrep -x dpkg >/dev/null; then
  printf "Waiting for dpkg to finish before compiling ROS headers.\n"
  while pgrep -x dpkg >/dev/null; do sleep 2; done
fi
source /opt/ros/jazzy/setup.bash
python3 "$HOME/ros2_ws/src/diff_drive_robot/deploy/check_ros_header.py"
sdk_revision=$(git -C "$HOME/robot_deps/YDLidar-SDK" rev-parse HEAD)
if [ -f "$HOME/robot_deps/.ydlidar_sdk_built_revision" ] &&    [ "$(cat "$HOME/robot_deps/.ydlidar_sdk_built_revision")" = "$sdk_revision" ] &&    [ -f "$HOME/robot_deps/ydlidar-install/lib/libydlidar_sdk.so" ]; then
  printf 'Using previously built YDLidar SDK.\n'
else
  cmake -S "$HOME/robot_deps/YDLidar-SDK" -B "$HOME/robot_deps/ydlidar-sdk-build"     -DCMAKE_INSTALL_PREFIX="$HOME/robot_deps/ydlidar-install" -DBUILD_SHARED_LIBS=ON
  cmake --build "$HOME/robot_deps/ydlidar-sdk-build" -j2
  cmake --install "$HOME/robot_deps/ydlidar-sdk-build"
  printf '%s\n' "$sdk_revision" > "$HOME/robot_deps/.ydlidar_sdk_built_revision"
fi
python3 "$HOME/ros2_ws/src/diff_drive_robot/deploy/fix_ydlidar_sdk_config.py"
export CMAKE_PREFIX_PATH="$HOME/robot_deps/ydlidar-install:${CMAKE_PREFIX_PATH:-}"
export LD_LIBRARY_PATH="$HOME/robot_deps/ydlidar-install/lib:${LD_LIBRARY_PATH:-}"
cd "$HOME/ros2_ws"
colcon build --base-paths src --build-base /dev/shm/diff_drive_pi_build --executor sequential \
  --packages-select my_robot_description diff_drive_hardware diff_drive_bringup ydlidar_ros2_driver \
  --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF
flock "$HOME/ros2_ws/.micro_ros_agent_build.lock" colcon build --base-paths src --build-base /dev/shm/diff_drive_pi_build --executor sequential --packages-select micro_ros_agent \
  --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -DUAGENT_USE_SYSTEM_LOGGER=OFF
printf '\nPi ARM64 build complete.\n'
