# Raspberry Pi deployment — 2026-10-19

Pi: `raspberrypi`, user `binhh`, Ubuntu 24.04.4 LTS aarch64, 8 GB RAM.
Ethernet: laptop `10.42.0.1` → Pi DHCP address `10.42.0.177`.
Project: `/home/binhh/ros2_ws/src/diff_drive_robot` on both machines.

## USB identification

Both adapters are CP2102 (`10c4:ea60`) and both report USB serial `0001`.
Their `/dev/serial/by-id` names collide. Use **by-path**, as configured in
`deploy/ports.env`, and keep devices in the same physical USB ports.

| Device | Observed tty | Stable physical path suffix |
|---|---|---|
| ESP32, black USB port | ttyUSB0 | usb-0:1.3:1.0-port0 |
| YDLIDAR, blue USB port | ttyUSB1 | usb-0:1.1:1.0-port0 |

Full path prefix:
`/dev/serial/by-path/platform-fd500000.pcie-pci-0000:01:00.0-`.
Lidar passive serial test at 115200 baud: 18,596 bytes / 2 s,
251 `AA 55` scan packet markers. Actual ROS scan validation is recorded below
once the native driver is built. A later six-second checksum-validated capture
received 730 valid packets at 4000.3 samples/s, with 19,186 valid distances
from 0.128 to 3.947 m. Config sample_rate was changed from 3 to 4 kHz to match
the measured device. Its exact X3/X3 Pro label has not been visually verified.

ESP32 is ESP32-D0WDQ6 revision 1.0, 40 MHz crystal, 4 MB flash.
Full original flash was read successfully before programming and stored on Pi:
`/home/binhh/robot_backups/esp32_before_diff_drive_20261019.bin` (permissions 0600).
SHA-256: `fb5a1e7e20d8f153f96c03dc97015092f6aef56c2dd7dddeb94345d77b3a260b`.
The backup is deliberately outside the project/source archive.

Programmed the project firmware's bootloader, partition table, boot_app0 and
application with esptool 4.8.1 at 460800 baud. Flash hashes verified successfully.
Application UART/micro-ROS baud is 921600. HARDWARE_CONFIRMED remains false;
motor PWM is locked. User confirmed that only USB is connected to ESP32:
no encoders, MPU6050 or L298N yet. This session cannot validate these sensors,
PID, motor direction, wheel odometry or the physical stop loop.

## Start commands after the build

Each command in a separate Pi terminal:

```bash
source ~/ros2_ws/src/diff_drive_robot/deploy/robot_env.sh
bash ~/ros2_ws/src/diff_drive_robot/deploy/start_agent.sh
```

```bash
bash ~/ros2_ws/src/diff_drive_robot/deploy/start_lidar.sh
```

Bring up actual motor control only after wiring/calibration and confirmation
flags are complete. `robot.launch.py mock:=true` is a software test, not physical
wheel odometry.

Build script: `deploy/build_pi.sh`.
Dependency installer: `deploy/install_pi_dependencies.sh` (interactive sudo).
Pi logs: `~/ros2_ws/pi_dependencies.log`, `~/ros2_ws/pi_build.log`.
Lidar SDK installs under `~/robot_deps/ydlidar-install`; the environment script
sets its library path. micro-ROS Agent is built natively for ARM64.

## Installation repairs and build layout

The Pi's pre-existing ROS installation had two checksum-invalid headers:
`rcl_interfaces/.../get_parameters__traits.hpp` and
`fastrtps/.../TypeIdentifier.h`. Reinstalled `ros-jazzy-rcl-interfaces` and
`ros-jazzy-fastrtps`. An audit of 266 installed ROS packages found only the latter
remaining after the first repair; both repaired packages subsequently verified clean.
This identifies damaged files, not their physical cause.

SDK 1.2.20's generated CMake export omitted its private library directory.
`deploy/fix_ydlidar_sdk_config.py` repairs that empty export; the SDK remains in
`~/robot_deps/ydlidar-install` with no global /usr/local installation.

Agent builds use the bundled spdlog 1.9.2 (`UAGENT_USE_SYSTEM_LOGGER=OFF`).
Switching from the system logger requires a fresh Agent build cache; fmt 9's
system logger rejected the upstream endpoint logging expressions.

Compilation uses `/dev/shm/diff_drive_pi_build`; final installs are normal file
copies under `~/ros2_ws/install`, not symlinks to RAM. After editing Pi source
configuration files, rerun `deploy/build_pi.sh`, or supply `robot_config:=` with
the full source YAML path when launching the base. The build cache disappears
on reboot; runtime installation files remain on the SD card.

## Physical lidar ROS test

Received 35 real `/scan` messages on the laptop over Ethernet, at 12.1 Hz;
frame `laser_frame`, 330 points in the initial fixed-resolution test,
201 valid points in the last sampled scan, distances 0.122–3.510 m.
Changed to `fixed_resolution: false` to retain native point-count variation,
and set nominal frequency to 12 Hz based on the observed device.

The kernel later reported `usb 1-1.1: USB disconnect` at 21:37:22.
After the user reconnected the blue USB port, the same by-path returned as
ttyUSB1. The installed native driver was restarted successfully. A subsequent
30-second laptop measurement received 364 scans at 12.12 Hz; the final scan had
330 points, 311 valid distances, 0.565–4.315 m. One checksum error occurred during
startup; no additional errors appeared during the following measurement.
These short-window tests do not establish long-duration USB connection stability.

## Final native build and integrated test

All five packages built successfully on ARM64: `my_robot_description`,
`diff_drive_hardware`, `diff_drive_bringup`, `ydlidar_ros2_driver` and
`micro_ros_agent`. The final Agent build completed with bundled spdlog; stderr
contained dependency clone messages. Installed executables resolve their libraries;
no installed symlinks point into `/dev/shm`.

With the actual ESP32 firmware and lidar running together, the laptop received:

| Topic | Samples / window | Rate | Latest stamp age |
|---|---|---|---|
| `/esp32/wheel_states` | 751 / 15 s | 50.00 Hz | 0.009 s |
| `/scan` | 171 / 15 s (discovery included) | 12.11 Hz | 0.137 s |

Wheel message names and array lengths were correct, values finite and epoch
timestamps synchronized. This verifies USB serial → micro-ROS Agent → DDS over
Ethernet. Bare ESP32 feedback does not validate encoder counts or motor motion.
No IMU readings are expected until MPU6050 is connected.

The laptop's Cyclone DDS printed missing type-hash metadata warnings for Agent
topics; both topic streams nevertheless passed the live data checks above.

Pi `robot.launch.py mock:=true` was separately tested on ROS_DOMAIN_ID=94:
forward displacement 0.20645 m, residual EKF velocity -0.00280 m/s after the
command timeout, and odom→base_footprint plus moving wheel TF received on laptop.
Both controllers activated. All mock test nodes were stopped afterward.

Agent and lidar were left running for inspection. RViz on laptop uses
`diff_drive_bringup/rviz/lidar_test.rviz`, fixed frame `laser_frame`, real `/scan`.
These launches are manual processes, not boot services. If Pi reboots, run the
two start commands above again; its DHCP address may change.

Repeat the live transport check on laptop:

```bash
source /opt/ros/jazzy/setup.bash
unset ROS_LOCALHOST_ONLY
export ROS_DOMAIN_ID=0 ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
python3 ~/ros2_ws/src/diff_drive_robot/tests/check_live_sensors.py --seconds 15
```

A second copy of the original ESP32 flash backup is stored on the laptop at
`/home/binhh/ros2_ws/robot_backups/pi_esp32_original_20261019.bin`, mode 0600,
with the same SHA-256 as the Pi backup.
