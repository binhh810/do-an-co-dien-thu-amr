#pragma once
// ESP32-WROOM DevKit ONLY. Confirm every pin against your exact board.
// Normal builds remain motor-locked. Supervised bench/floor builds enable
// motors with a fresh-command watchdog. Floor duration can be disabled explicitly.
#ifndef ROBOT_BENCH_TEST
#define ROBOT_BENCH_TEST 0
#endif
#ifndef ROBOT_FLOOR_TEST
#define ROBOT_FLOOR_TEST 0
#endif
#ifndef ROBOT_FLOOR_MAX_COMMAND_MS
#define ROBOT_FLOOR_MAX_COMMAND_MS 18000
#endif
static_assert(ROBOT_FLOOR_MAX_COMMAND_MS == 0 || ROBOT_FLOOR_MAX_COMMAND_MS >= 300,
              "Floor duration must be disabled (0) or at least 300ms");
#ifndef ROBOT_FLOOR_MAX_WHEEL_RAD_S
#define ROBOT_FLOOR_MAX_WHEEL_RAD_S 1.0
#endif
static_assert(ROBOT_FLOOR_MAX_WHEEL_RAD_S > 0.0 && ROBOT_FLOOR_MAX_WHEEL_RAD_S <= 3.4,
              "Supervised floor speed must remain within the normal 3.4 rad/s limit");
#ifndef ROBOT_BENCH_PWM_TEST
#define ROBOT_BENCH_PWM_TEST 0
#endif
#ifndef ROBOT_BENCH_PWM_MAX_MS
#define ROBOT_BENCH_PWM_MAX_MS 300
#endif
static_assert(ROBOT_BENCH_PWM_MAX_MS >= 50 && ROBOT_BENCH_PWM_MAX_MS <= 5000,
              "Supervised PWM pulses must be between 50 ms and 5 seconds");
constexpr bool HARDWARE_CONFIRMED = ROBOT_BENCH_TEST == 1 || ROBOT_BENCH_PWM_TEST == 1 || ROBOT_FLOOR_TEST == 1;
// Counts per OUTPUT wheel revolution with quadrature x4, after gearbox.
// Example formula: encoder cycles/motor revolution * 4 * measured gear ratio.
// User-selected visual calibration 2026-12-04, including coast:
// left 11164 counts / 370 degrees; right 11505 counts / 380 degrees.
constexpr double LEFT_COUNTS_PER_WHEEL_REV = 10862.0;
constexpr double RIGHT_COUNTS_PER_WHEEL_REV = 10899.0;
constexpr double COUNTS_PER_WHEEL_REV[2] = {LEFT_COUNTS_PER_WHEEL_REV, RIGHT_COUNTS_PER_WHEEL_REV};
static_assert(LEFT_COUNTS_PER_WHEEL_REV > 0 && RIGHT_COUNTS_PER_WHEEL_REV > 0,
              "Both wheel encoder calibrations must be positive");
// Both wheels observed moving forward; raw left counts were negative.
constexpr int LEFT_ENCODER_SIGN = -1, RIGHT_ENCODER_SIGN = 1;
constexpr int LEFT_MOTOR_SIGN = 1, RIGHT_MOTOR_SIGN = 1;
// Physical left/right corrected by user 2026-12-04, viewed facing forward.
// L298N channel B drives the physical left wheel; channel A drives the right.
constexpr int LEFT_EN = 32, LEFT_IN1 = 25, LEFT_IN2 = 33;
constexpr int RIGHT_EN = 14, RIGHT_IN1 = 26, RIGHT_IN2 = 27;
constexpr int LEFT_A = 35, LEFT_B = 39, RIGHT_A = 34, RIGHT_B = 36;
constexpr int SDA_PIN = 21, SCL_PIN = 22;
// External 3.3V pull-up required. Closed run loop connects pin to GND.
// Opening loop (E-stop or broken wire) immediately disables PWM.
// Also use a physical E-stop cutting motor power independently of firmware.
constexpr int RUN_LOOP_PIN = 23;
constexpr int MPU_ADDR = 0x68;
// MPU6050 CONFIG DLPF_CFG=6: accel/gyro 5 Hz, ~19 ms sensor filter delay.
// Slow differential-drive platform publishes at 50 Hz; attenuate lidar vibration.
constexpr uint8_t MPU_DLPF_CFG = 6;
constexpr uint32_t BAUD_RATE = 921600;
constexpr uint32_t COMMAND_TIMEOUT_MS = 250;
constexpr double MAX_WHEEL_RAD_S = ROBOT_FLOOR_TEST ? ROBOT_FLOOR_MAX_WHEEL_RAD_S :
  ((ROBOT_BENCH_TEST || ROBOT_BENCH_PWM_TEST) ? 1.0 : 3.4);
// Supervised per-wheel tuning trial 2026-12-05. Index 0=left, 1=right.
// Left transient lag observed on floor; these new gains require a repeat test.
#if ROBOT_BENCH_TEST || ROBOT_FLOOR_TEST
constexpr double KP[2] = {25.0, 20.0};
constexpr double KI[2] = {30.0, 20.0};
constexpr double KD[2] = {0.0, 0.0};
constexpr double KFF[2] = {25.0, 25.0};
constexpr double KS[2] = {129.0, 125.0};
#else
// Original starting gains; normal builds remain motor-locked.
constexpr double KP[2] = {25.0, 25.0}, KI[2] = {30.0, 30.0};
constexpr double KD[2] = {0.0, 0.0}, KFF[2] = {35.0, 35.0}, KS[2] = {0.0, 0.0};
#endif
constexpr int PWM_MAX = ROBOT_BENCH_PWM_TEST ? 255 : 200;
