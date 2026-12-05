`diff_drive_bringup/config/nav2.yaml` is based on the installed ROS 2 Jazzy
`nav2_bringup/params/nav2_params.yaml` from Navigation2, distributed under
Apache-2.0. Its speed limits, footprint and related settings have been modified.
Source: https://github.com/ros-navigation/navigation2
License text: `LICENSE.Apache-2.0` in this directory.

The SLAM parameter file is based on installed slam_toolbox's online async
mapping configuration: https://github.com/SteveMacenski/slam_toolbox
The DXF reference was supplied by the user; it is not covered by this project's
software license.

micro_ros_platformio and YDLIDAR dependencies retain their upstream licenses.
Build dependencies downloaded in `.pio` are generated files, excluded from the
source bundle and from Git.
