#!/usr/bin/env bash
# Run in an interactive Pi terminal; sudo asks here, never in chat.
set -euo pipefail
export LC_ALL=C.UTF-8
sudo -v
sudo apt-get -o Acquire::ForceIPv4=true -o Acquire::http::Timeout=30 -o Acquire::Retries=2 -o Acquire::http::Pipeline-Depth=0 update
sudo apt-get -o Acquire::ForceIPv4=true -o Acquire::http::Timeout=30 -o Acquire::Retries=2 -o Acquire::http::Pipeline-Depth=0 install -y \
  build-essential cmake git curl libssl-dev libasio-dev libtinyxml2-dev libspdlog-dev \
  python3-colcon-common-extensions python3-yaml python3-serial python3-rosdep python3-venv \
  ros-jazzy-ros2-control ros-jazzy-ros2-controllers ros-jazzy-robot-localization \
  ros-jazzy-xacro ros-jazzy-robot-state-publisher \
  ros-jazzy-rmw-fastrtps-cpp ros-jazzy-rmw-fastrtps-shared-cpp ros-jazzy-micro-ros-msgs \
  ros-jazzy-rosidl-default-generators ros-jazzy-ament-cmake-gtest ros-jazzy-ament-lint-auto
if ! id -nG "$USER" | tr ' ' '\n' | grep -qx dialout; then
  sudo usermod -aG dialout "$USER"
fi
printf '\nPi dependency installation complete.\n'
