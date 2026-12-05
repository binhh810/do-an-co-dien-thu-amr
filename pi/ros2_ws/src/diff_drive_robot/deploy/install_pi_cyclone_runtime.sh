#!/usr/bin/env bash
set -euo pipefail
# Official architecture-matched ROS packages, extracted privately; no sudo.
robot_runtime="$HOME/robot_deps/cyclone-runtime"
robot_debs="$HOME/robot_deps/cyclone-debs"
mkdir -p "$robot_runtime" "$robot_debs"
cd "$robot_debs"
apt-get download ros-jazzy-rmw-cyclonedds-cpp ros-jazzy-cyclonedds \
  ros-jazzy-iceoryx-binding-c ros-jazzy-iceoryx-hoofs ros-jazzy-iceoryx-posh
for pkg in ./*.deb; do dpkg-deb -x "$pkg" "$robot_runtime"; done
sha256sum ./*.deb > "$robot_runtime/package-sha256.txt"
echo "Runtime extracted to $robot_runtime; source deploy/robot_env.sh"
