# Encoder timeout regression tests

The executable refuses to run outside ROS_DOMAIN_ID=77. Never connect a real robot to that domain. The fake peer publishes synthetic wheel feedback and wheel commands.

Build the hardware package first, then source the workspace and run:

```bash
cmake -S src/diff_drive_robot/tools/feedback_integration -B /tmp/robot-feedback-tests
cmake --build /tmp/robot-feedback-tests -j2
env ROS_DOMAIN_ID=77 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST RMW_IMPLEMENTATION=rmw_fastrtps_cpp /tmp/robot-feedback-tests/check_feedback
```

Checks normal command delivery, proportional wheel saturation in forward/reverse/turning commands, a delayed controller cycle with live feedback, zero command on stale cycles, the unchanged 0.3-second feedback timeout, reconfiguration, and rejection of stale/future timestamps and malformed feedback.

For real robot diagnosis, `../diagnose_encoder.py` records wheel/IMU/status/command arrival gaps, header age, observer loop gaps, boot ID, PWM and CPU load. It never publishes commands. `../check_discovery_churn.py` creates and destroys passive subscribers to reproduce discovery activity. `../check_zero_command_load.py` publishes only zero Twist at 10 Hz. Switch motor power off before fault injection or restarting/flashing hardware.

An observer loop stall can look like a topic delivery gap: always compare its `max_loop_gap` with controller timeout diagnostics and agent reconnect events before assigning a cause. A short successful run does not establish that the runtime fault is fixed.


Private/public domain regression (all synthetic, localhost):

```bash
env ROS_DOMAIN_ID=77 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST RMW_IMPLEMENTATION=rmw_fastrtps_cpp /tmp/robot-feedback-tests/check_feedback --split-domain
```

The test creates its fake encoder peer and hardware context in domain78 while repeatedly creating public endpoints in domain77. It checks that discovery on the public graph does not interrupt the private encoder path. Never run any real robot in domains77-79.
