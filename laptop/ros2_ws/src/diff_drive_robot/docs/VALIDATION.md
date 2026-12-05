# Verification — 2026-10-19

Platform: local x86_64 Ubuntu 24.04, ROS 2 Jazzy.
These initial software checks were completed before hardware connection.
Subsequent Pi/ESP32/lidar deployment and hardware results are in `PI_SETUP.md`.

- `colcon build --packages-select my_robot_description diff_drive_hardware diff_drive_bringup --symlink-install`: passed.
- Python launch/script syntax, package XML and YAML/RViz parsing: passed.
- Expanded real URDF and `check_urdf`: passed. Robot has base_footprint, base_link,
  two wheel joints and fixed laser/IMU frames; no Gazebo drive plugin in real URDF.
- Both controller spawners activate successfully with GenericSystem mock hardware.
- Final geometry mock test: forward displacement 0.2065 m, then command timeout stops
  output (EKF residual velocity -0.00282 m/s). Full odom→base→wheel TF available.
- Actual Esp32System plugin with a test ROS peer on separate ROS_DOMAIN_ID=91:
  0.2112 m forward displacement and timeout stop. This emulates ROS topics;
  it does not test UART/XRCE-DDS transport or the physical encoder.
- Killed the peer: plugin detected encoder timeout and controller_manager marked the
  hardware/controllers for deactivation. The installed controller_manager also logs
  a secondary mode-switch error after hardware interfaces become unavailable.
  Restart bringup after a communication/reset fault. Firmware separately enforces
  a 250 ms watchdog; its timing still needs bench testing.
- SLAM Toolbox configured/activated, accepted synthetic LaserScan, saved an 80×80
  occupancy grid at 0.05 m/cell. This checks the TF/configuration path, not real scan quality.
- Nav2 + AMCL loaded the saved synthetic map. Localization and navigation lifecycle
  managers both reached `Managed nodes are active` after setting initial pose.
  No real-world goal navigation performance is claimed.
- Vendor YDLidar-SDK and driver humble branch compiled in /tmp against local Jazzy.
  Driver node executable linked successfully. Subsequent real lidar transport
  checks are recorded in `PI_SETUP.md`; mounting/scan direction still need validation.
- Real bringup rejects unconfirmed hardware configuration before launching nodes.

## Still needs physical validation

Measured motor/encoder signs, encoder counts/revolution, motor voltage/current,
L298N thermal capacity, PID tuning, MPU6050 mounting and bias, exact lidar model,
scan direction, long-duration USB stability, measured wheel separation,
real footprint, stopping distance and E-stop. Current 225 mm separation is an estimate
from chassis recesses plus an assumed 25 mm tire width.

## ESP32 build

PlatformIO ESP32 target compiled and linked successfully, Arduino ESP32 2.0.17,
espressif32 6.10.0, micro_ros_platformio commit
`cfee17faffaa532363b7151dd13af6a85c69d3c1`, ROS distro Jazzy, serial 921600.
Static RAM: 52,208 / 327,680 bytes (15.9%). Flash: 379,545 / 1,310,720 bytes (29.0%).
These size reports exclude runtime allocations/stack high-water measurements.

Binary artifacts, offsets and SHA-256 hashes are under
`firmware/esp32_micro_ros/artifacts/manifest.json`.
Prebuilt firmware has HARDWARE_CONFIRMED=false: motor PWM stays disabled while
encoder/IMU feedback can be inspected. Rebuild after checking wiring and enabling
HARDWARE_CONFIRMED. This initial build did not include flashing or a transport test. See `PI_SETUP.md`
for the subsequent device deployment; no motor bench test is claimed.

Nonfatal build warnings: legacy-compatible hardware_interface on_init overload
and rclc timer initialization API are deprecated in the installed libraries.

All test-only ROS nodes were stopped after validation. The actual Pi Agent/lidar
and laptop scan RViz were left running after hardware transport tests. Source builds and test
logs were stored under /tmp/diff_* on the development machine; their paths are
not runtime dependencies.
