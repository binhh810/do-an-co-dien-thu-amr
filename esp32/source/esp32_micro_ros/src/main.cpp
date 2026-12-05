#include <Arduino.h>
#include <Wire.h>
#include <driver/gpio.h>
#include <micro_ros_platformio.h>
#include <rcl/rcl.h>
#include <rclc/rclc.h>
#include <rclc/executor.h>
#include <rmw_microros/rmw_microros.h>
#include <sensor_msgs/msg/joint_state.h>
#include <sensor_msgs/msg/imu.h>
#include <std_msgs/msg/u_int32.h>
#include <geometry_msgs/msg/vector3_stamped.h>
#include <rosidl_runtime_c/string_functions.h>
#include <rosidl_runtime_c/primitives_sequence_functions.h>
#include <esp_timer.h>
#include <cmath>
#include "robot_config.h"
#include "bounded_serial_read.h"
#include "transport_health.h"
#ifndef ROBOT_BOUNDED_SERIAL_READ
#define ROBOT_BOUNDED_SERIAL_READ 1
#endif
#ifndef ROBOT_SERIAL_RX_BUFFER_SIZE
#define ROBOT_SERIAL_RX_BUFFER_SIZE 2048
#endif

extern "C" size_t platformio_transport_read(uxrCustomTransport *, uint8_t *, size_t, int, uint8_t *);
static uint32_t max_read_us=0, max_ping_us=0, max_sync_us=0, max_spin_us=0;
static uint32_t reconnect_count=0, disconnect_reason=0;
static TransportHealth transport_health;
static bool robot_transport_open(uxrCustomTransport *) {return true;}
static bool robot_transport_close(uxrCustomTransport *) {return true;}
static size_t robot_transport_write(uxrCustomTransport *t,const uint8_t *b,size_t n,uint8_t *error) {
  *error=0; return static_cast<HardwareSerial *>(t->args)->write(b,n);
}
static size_t robot_transport_read(uxrCustomTransport *t,uint8_t *b,size_t n,int timeout,uint8_t *error) {
  const uint32_t started=micros();
  *error=0;
#if ROBOT_BOUNDED_SERIAL_READ
  const size_t received=bounded_serial_read(*static_cast<HardwareSerial *>(t->args),b,n,timeout,
    [](){return uint32_t(millis());},[](){delay(1);});
#else
  const size_t received=platformio_transport_read(t,b,n,timeout,error);
#endif
  max_read_us=std::max(max_read_us,uint32_t(micros()-started));
  return received;
}

// Serial is exclusively XRCE-DDS. Never Serial.print debug text on this port.
static portMUX_TYPE lock = portMUX_INITIALIZER_UNLOCKED;
static volatile int64_t ticks[2] = {0, 0};
static uint8_t previous_ab[2];
static double target[2] = {0, 0}, wheel_pos[2] = {0, 0}, wheel_vel[2] = {0, 0};
static volatile uint8_t applied_pwm[2] = {0, 0};
static uint32_t last_command_ms = 0;
static bool transport_ready = false;
static DRAM_ATTR int enc_a[2] = {LEFT_A, RIGHT_A}, enc_b[2] = {LEFT_B, RIGHT_B};
static DRAM_ATTR int enc_sign[2] = {LEFT_ENCODER_SIGN, RIGHT_ENCODER_SIGN};
static const int motor_sign[2] = {LEFT_MOTOR_SIGN, RIGHT_MOTOR_SIGN};
static const int in1[2] = {LEFT_IN1, RIGHT_IN1}, in2[2] = {LEFT_IN2, RIGHT_IN2};
static DRAM_ATTR int8_t quadrature[16] = {0,-1,1,0, 1,0,0,-1, -1,0,0,1, 0,1,-1,0};
static void IRAM_ATTR encoder(void *arg) {
  const int i = reinterpret_cast<intptr_t>(arg);
  const uint8_t ab = (gpio_get_level(static_cast<gpio_num_t>(enc_a[i])) << 1) |
                     gpio_get_level(static_cast<gpio_num_t>(enc_b[i]));
  portENTER_CRITICAL_ISR(&lock);
  ticks[i] += quadrature[(previous_ab[i] << 2) | ab] * enc_sign[i];
  previous_ab[i] = ab;
  portEXIT_CRITICAL_ISR(&lock);
}
static void motor(int i, double value) {
  const int pwm = constrain(static_cast<int>(std::abs(value)), 0, PWM_MAX);
  value *= motor_sign[i];
  // Remove PWM before reversing bridge direction.
  ledcWrite(i, 0);
  digitalWrite(in1[i], pwm && value > 0 ? HIGH : LOW);
  digitalWrite(in2[i], pwm && value < 0 ? HIGH : LOW);
  ledcWrite(i, pwm);
  applied_pwm[i] = pwm;
}
static void disable_commands() {
  portENTER_CRITICAL(&lock);
  transport_ready = false; target[0] = target[1] = 0;
  portEXIT_CRITICAL(&lock);
}
static void clear_commands() {
  portENTER_CRITICAL(&lock);
  target[0]=target[1]=0; last_command_ms=0;
  portEXIT_CRITICAL(&lock);
}
// Dedicated task: ROS serial reconnection and I2C timeouts cannot delay motor watchdog.
static void control_task(void *) {
  TickType_t wake = xTaskGetTickCount();
  int64_t last_ticks[2] = {0,0};
  double integral[2] = {0,0}, last_error[2] = {0,0}, filtered_speed[2] = {0,0};
#if ROBOT_BENCH_TEST || ROBOT_BENCH_PWM_TEST || ROBOT_FLOOR_TEST
  uint32_t pulse_start_ms[2] = {0,0};
#endif
  int64_t last_us = esp_timer_get_time();
  while(true) {
    vTaskDelayUntil(&wake, pdMS_TO_TICKS(10));
    int64_t now_us = esp_timer_get_time();
    double dt = (now_us-last_us)*1e-6; last_us = now_us;
    int64_t count[2]; double cmd[2]; bool enabled;
    portENTER_CRITICAL(&lock);
    for(int i=0;i<2;i++) {count[i]=ticks[i]; cmd[i]=target[i];}
    enabled = transport_ready && (uint32_t(millis()-last_command_ms) < COMMAND_TIMEOUT_MS);
    portEXIT_CRITICAL(&lock);
    enabled = enabled && HARDWARE_CONFIRMED && COUNTS_PER_WHEEL_REV[0] > 0 && COUNTS_PER_WHEEL_REV[1] > 0 &&
              digitalRead(RUN_LOOP_PIN)==LOW && dt>0 && dt<0.1;
    for(int i=0;i<2;i++) {
      double factor = COUNTS_PER_WHEEL_REV[i]>0 ? 2*PI/COUNTS_PER_WHEEL_REV[i] : 0;
      double raw_speed = (count[i]-last_ticks[i])*factor/dt;
      filtered_speed[i] += (dt/(0.04+dt))*(raw_speed-filtered_speed[i]);
      double speed = filtered_speed[i];
      last_ticks[i]=count[i];
      portENTER_CRITICAL(&lock);
      wheel_pos[i]=count[i]*factor; wheel_vel[i]=speed;
      portEXIT_CRITICAL(&lock);
      if(!enabled || std::abs(cmd[i])<0.01) {
#if ROBOT_BENCH_TEST || ROBOT_BENCH_PWM_TEST || ROBOT_FLOOR_TEST
        pulse_start_ms[i]=0;
#endif
        integral[i]=last_error[i]=0; motor(i,0); continue;
      }
#if ROBOT_BENCH_TEST || ROBOT_BENCH_PWM_TEST || ROBOT_FLOOR_TEST
      // Bench pulse caps remain enforced. A floor build may explicitly
      // disable its trial cap; command watchdog and run loop remain mandatory.
      if(pulse_start_ms[i]==0) pulse_start_ms[i]=millis();
      const uint32_t max_pulse_ms = ROBOT_BENCH_PWM_TEST ? ROBOT_BENCH_PWM_MAX_MS : (ROBOT_FLOOR_TEST ? ROBOT_FLOOR_MAX_COMMAND_MS : 3000);
      if(max_pulse_ms > 0 && uint32_t(millis()-pulse_start_ms[i])>=max_pulse_ms) {
        integral[i]=last_error[i]=0; motor(i,0); continue;
      }
#endif
#if ROBOT_BENCH_PWM_TEST
      motor(i,255.0*cmd[i]);
      continue;
#endif
#if ROBOT_BENCH_TEST || ROBOT_FLOOR_TEST
      // Supervised bench/floor-test start assist only. Never active in normal
      // builds. Stop assist early once encoder motion is detected.
      if(uint32_t(millis()-pulse_start_ms[i])<120 && std::abs(speed)<0.3) {
        motor(i,std::copysign(200.0,cmd[i])); continue;
      }
#endif
      double error=cmd[i]-speed;
      double proposed=constrain(integral[i]+error*dt,-3.0,3.0);
      double effort=std::copysign(KS[i],cmd[i])+KFF[i]*cmd[i]+KP[i]*error+KI[i]*proposed+KD[i]*(error-last_error[i])/dt;
      // Conditional integration avoids winding up against PWM saturation.
      if(std::abs(effort)<PWM_MAX || error*effort<0) integral[i]=proposed;
      last_error[i]=error;
      motor(i,constrain(effort,-double(PWM_MAX),double(PWM_MAX)));
    }
  }
}
static rcl_allocator_t allocator;
static rclc_support_t support;
static rcl_node_t node;
static rcl_publisher_t state_pub, imu_pub, status_pub, timing_pub, transport_state_pub;
static rcl_subscription_t command_sub;
static rcl_timer_t timer;
static rclc_executor_t executor;
static sensor_msgs__msg__JointState states;
static sensor_msgs__msg__Imu imu;
static std_msgs__msg__UInt32 status;
static geometry_msgs__msg__Vector3Stamped command;
static geometry_msgs__msg__Vector3Stamped transport_timing, transport_state;
static double gyro_bias[3] = {0,0,0};
static bool imu_ok = false;
static bool write_reg(uint8_t reg, uint8_t value) {
  Wire.beginTransmission(MPU_ADDR); Wire.write(reg); Wire.write(value);
  return Wire.endTransmission()==0;
}
static bool read_mpu(double *acc, double *gyro) {
  Wire.beginTransmission(MPU_ADDR); Wire.write(0x3B);
  if(Wire.endTransmission(false)!=0) return false;
  if(Wire.requestFrom(MPU_ADDR,14)!=14) return false;
  int16_t raw[7];
  for(int i=0;i<7;i++) raw[i]=static_cast<int16_t>((Wire.read()<<8)|Wire.read());
  for(int i=0;i<3;i++) {acc[i]=raw[i]*9.80665/16384.0; gyro[i]=raw[i+4]*(PI/180.0)/131.0;}
  return true;
}
static void stamp(builtin_interfaces__msg__Time &out) {
  int64_t ns=rmw_uros_epoch_nanos(); out.sec=ns/1000000000LL; out.nanosec=ns%1000000000LL;
}
static void on_command(const void *msg) {
  auto *m=static_cast<const geometry_msgs__msg__Vector3Stamped *>(msg);
  int64_t age=rmw_uros_epoch_millis()-(int64_t(m->header.stamp.sec)*1000 + m->header.stamp.nanosec/1000000);
  bool valid=transport_health.epoch_valid(millis()) && age>=-100 && age<COMMAND_TIMEOUT_MS &&
    std::isfinite(m->vector.x) && std::isfinite(m->vector.y) &&
    digitalRead(RUN_LOOP_PIN)==LOW;
  portENTER_CRITICAL(&lock);
  target[0]=valid ? constrain(m->vector.x,-MAX_WHEEL_RAD_S,MAX_WHEEL_RAD_S) : 0;
  target[1]=valid ? constrain(m->vector.y,-MAX_WHEEL_RAD_S,MAX_WHEEL_RAD_S) : 0;
  if(valid) last_command_ms=millis();
  portEXIT_CRITICAL(&lock);
}
static void publish_timer(rcl_timer_t *, int64_t) {
  if(!transport_health.epoch_valid(millis())) return;
  stamp(states.header.stamp);
  portENTER_CRITICAL(&lock);
  for(int i=0;i<2;i++) {states.position.data[i]=wheel_pos[i]; states.velocity.data[i]=wheel_vel[i];}
  portEXIT_CRITICAL(&lock);
  // No encoder calibration: do not advertise fabricated zero feedback.
  if(COUNTS_PER_WHEEL_REV[0]>0 && COUNTS_PER_WHEEL_REV[1]>0) {rcl_ret_t rc=rcl_publish(&state_pub,&states,nullptr); (void)rc;}
  // /esp32/status bits: 0=motor build enabled, 1=run loop closed,
  // 2=IMU initialized, 3=transport ready, 4=command fresh, 5=time synchronized,
  // 6=open-loop PWM pulse test build.
  // Bits 8..11=left A/B,right A/B; 12..14=last disconnect reason;
  // 16..23=left PWM; 24..31=right PWM.
  bool ready, fresh;
  portENTER_CRITICAL(&lock);
  ready=transport_ready;
  fresh=last_command_ms!=0 && uint32_t(millis()-last_command_ms)<COMMAND_TIMEOUT_MS;
  portEXIT_CRITICAL(&lock);
  status.data=uint32_t(HARDWARE_CONFIRMED) |
    (uint32_t(digitalRead(RUN_LOOP_PIN)==LOW)<<1) |
    (uint32_t(imu_ok)<<2) | (uint32_t(ready)<<3) | (uint32_t(fresh)<<4) |
    (uint32_t(transport_health.epoch_valid(millis()))<<5) |
    (uint32_t(ROBOT_BENCH_PWM_TEST!=0)<<6) |
    (uint32_t(digitalRead(LEFT_A))<<8) | (uint32_t(digitalRead(LEFT_B))<<9) |
    (uint32_t(digitalRead(RIGHT_A))<<10) | (uint32_t(digitalRead(RIGHT_B))<<11) |
    ((disconnect_reason&7u)<<12) |
    (uint32_t(applied_pwm[0])<<16) | (uint32_t(applied_pwm[1])<<24);
  {rcl_ret_t rc=rcl_publish(&status_pub,&status,nullptr); (void)rc;}
  static uint32_t last_diagnostic_ms=0;
  if(uint32_t(millis()-last_diagnostic_ms)>=1000) {
    last_diagnostic_ms=millis();
    // timing: maximum serial read, ping, sync duration in milliseconds.
    stamp(transport_timing.header.stamp);
    transport_timing.vector.x=max_read_us/1000.0;
    transport_timing.vector.y=max_ping_us/1000.0;
    transport_timing.vector.z=max_sync_us/1000.0;
    // state: uptime seconds, reconnect count, maximum executor-spin ms.
    stamp(transport_state.header.stamp);
    transport_state.vector.x=millis()/1000.0;
    transport_state.vector.y=reconnect_count;
    transport_state.vector.z=max_spin_us/1000.0;
    // Reason: 0=boot, 1=ping, 2=time sync, 3=executor error.
    {rcl_ret_t rc=rcl_publish(&timing_pub,&transport_timing,nullptr); (void)rc;}
    {rcl_ret_t rc=rcl_publish(&transport_state_pub,&transport_state,nullptr); (void)rc;}
  }
  double acc[3],gyro[3];
  if(imu_ok && read_mpu(acc,gyro)) {
    stamp(imu.header.stamp);
    imu.angular_velocity.x=gyro[0]-gyro_bias[0]; imu.angular_velocity.y=gyro[1]-gyro_bias[1]; imu.angular_velocity.z=gyro[2]-gyro_bias[2];
    imu.linear_acceleration.x=acc[0]; imu.linear_acceleration.y=acc[1]; imu.linear_acceleration.z=acc[2];
    rcl_ret_t rc=rcl_publish(&imu_pub,&imu,nullptr); (void)rc;
  }
}
static void destroy_entities() {
  disable_commands();
  transport_health.epoch_initialized=false;
  if(support.context.impl) rmw_uros_set_context_entity_destroy_session_timeout(rcl_context_get_rmw_context(&support.context),0);
  // Each handle starts zero-initialized. fini failures during partial creation are harmless.
  rcl_ret_t rc;
  rc=rclc_executor_fini(&executor); (void)rc;
  rc=rcl_timer_fini(&timer); (void)rc;
  rc=rcl_subscription_fini(&command_sub,&node); (void)rc;
  rc=rcl_publisher_fini(&state_pub,&node); (void)rc;
  rc=rcl_publisher_fini(&imu_pub,&node); (void)rc;
  rc=rcl_publisher_fini(&status_pub,&node); (void)rc;
  rc=rcl_publisher_fini(&timing_pub,&node); (void)rc;
  rc=rcl_publisher_fini(&transport_state_pub,&node); (void)rc;
  rc=rcl_node_fini(&node); (void)rc;
  rc=rclc_support_fini(&support); (void)rc;
}
static bool create_entities() {
  support={}; node=rcl_get_zero_initialized_node();
  state_pub=rcl_get_zero_initialized_publisher(); imu_pub=rcl_get_zero_initialized_publisher();
  status_pub=rcl_get_zero_initialized_publisher();
  timing_pub=rcl_get_zero_initialized_publisher(); transport_state_pub=rcl_get_zero_initialized_publisher();
  command_sub=rcl_get_zero_initialized_subscription(); timer=rcl_get_zero_initialized_timer();
  executor=rclc_executor_get_zero_initialized_executor();
  allocator=rcl_get_default_allocator();
  if(rclc_support_init(&support,0,nullptr,&allocator)!=RCL_RET_OK) return false;
  if(rclc_node_init_default(&node,"esp32_base","",&support)!=RCL_RET_OK) return false;
  if(rclc_publisher_init_best_effort(&state_pub,&node,ROSIDL_GET_MSG_TYPE_SUPPORT(sensor_msgs,msg,JointState),"/esp32/wheel_states")!=RCL_RET_OK) return false;
  if(rclc_publisher_init_best_effort(&imu_pub,&node,ROSIDL_GET_MSG_TYPE_SUPPORT(sensor_msgs,msg,Imu),"/imu/data_raw")!=RCL_RET_OK) return false;
  if(rclc_publisher_init_best_effort(&status_pub,&node,ROSIDL_GET_MSG_TYPE_SUPPORT(std_msgs,msg,UInt32),"/esp32/status")!=RCL_RET_OK) return false;
  if(rclc_publisher_init_best_effort(&timing_pub,&node,ROSIDL_GET_MSG_TYPE_SUPPORT(geometry_msgs,msg,Vector3Stamped),"/esp32/transport_timing")!=RCL_RET_OK) return false;
  if(rclc_publisher_init_best_effort(&transport_state_pub,&node,ROSIDL_GET_MSG_TYPE_SUPPORT(geometry_msgs,msg,Vector3Stamped),"/esp32/transport_state")!=RCL_RET_OK) return false;
  if(rclc_subscription_init_best_effort(&command_sub,&node,ROSIDL_GET_MSG_TYPE_SUPPORT(geometry_msgs,msg,Vector3Stamped),"/esp32/wheel_command")!=RCL_RET_OK) return false;
  if(rclc_timer_init_default(&timer,&support,RCL_MS_TO_NS(20),publish_timer)!=RCL_RET_OK) return false;
  if(rclc_executor_init(&executor,&support.context,2,&allocator)!=RCL_RET_OK) return false;
  if(rclc_executor_add_subscription(&executor,&command_sub,&command,on_command,ON_NEW_DATA)!=RCL_RET_OK) return false;
  if(rclc_executor_add_timer(&executor,&timer)!=RCL_RET_OK) return false;
  if(rmw_uros_sync_session(1000)!=RMW_RET_OK) return false;
  portENTER_CRITICAL(&lock); transport_ready=true; last_command_ms=0; portEXIT_CRITICAL(&lock);
  transport_health={};
  transport_health.on_sync_success(millis());
  return true;
}
void setup() {
  pinMode(RUN_LOOP_PIN,INPUT_PULLUP);
  for(int i=0;i<2;i++) {
    pinMode(in1[i],OUTPUT); pinMode(in2[i],OUTPUT);
    ledcSetup(i,20000,8); ledcAttachPin(i==0 ? LEFT_EN:RIGHT_EN,i); motor(i,0);
    // GPIO34/35/36/39 have no internal pullups: open-collector encoders need
    // external pullups to 3.3V. Never feed 5V logic into these inputs.
    pinMode(enc_a[i],INPUT); pinMode(enc_b[i],INPUT);
    previous_ab[i]=(digitalRead(enc_a[i])<<1)|digitalRead(enc_b[i]);
    attachInterruptArg(enc_a[i],encoder,reinterpret_cast<void *>(intptr_t(i)),CHANGE);
    attachInterruptArg(enc_b[i],encoder,reinterpret_cast<void *>(intptr_t(i)),CHANGE);
  }
  xTaskCreatePinnedToCore(control_task,"wheel_pid",4096,nullptr,3,nullptr,1);
  Wire.begin(SDA_PIN,SCL_PIN); Wire.setTimeOut(10); Wire.setClock(400000);
  imu_ok=write_reg(0x6B,0x01) && write_reg(0x1B,0) && write_reg(0x1C,0) && write_reg(0x1A,MPU_DLPF_CFG);
  if(imu_ok) {
    double acc[3],g[3]; int samples=0;
    // Keep the robot motionless while collecting gyro bias at startup.
    for(int j=0;j<300;j++) {if(read_mpu(acc,g)) {for(int i=0;i<3;i++) gyro_bias[i]+=g[i]; samples++;} delay(5);}
    imu_ok=samples>250;
    if(samples) for(double &v:gyro_bias) v/=samples;
  }
  sensor_msgs__msg__JointState__init(&states); sensor_msgs__msg__Imu__init(&imu);
  geometry_msgs__msg__Vector3Stamped__init(&command);
  geometry_msgs__msg__Vector3Stamped__init(&transport_timing);
  geometry_msgs__msg__Vector3Stamped__init(&transport_state);
  // Allocate sequences once, outside the control/publish loop.
  rosidl_runtime_c__String__Sequence__init(&states.name,2);
  rosidl_runtime_c__String__assign(&states.name.data[0],"left_wheel_joint");
  rosidl_runtime_c__String__assign(&states.name.data[1],"right_wheel_joint");
  rosidl_runtime_c__double__Sequence__init(&states.position,2);
  rosidl_runtime_c__double__Sequence__init(&states.velocity,2);
  rosidl_runtime_c__String__assign(&imu.header.frame_id,"imu_link");
  rosidl_runtime_c__String__assign(&command.header.frame_id,"base_footprint");
  imu.orientation_covariance[0]=-1; // No orientation estimate / magnetometer.
  imu.angular_velocity_covariance[0]=imu.angular_velocity_covariance[4]=imu.angular_velocity_covariance[8]=0.0025;
  imu.linear_acceleration_covariance[0]=imu.linear_acceleration_covariance[4]=imu.linear_acceleration_covariance[8]=0.1;
  Serial.setRxBufferSize(ROBOT_SERIAL_RX_BUFFER_SIZE);
  Serial.begin(BAUD_RATE);
  rmw_uros_set_custom_transport(true,&Serial,robot_transport_open,robot_transport_close,
    robot_transport_write,robot_transport_read);
}
void loop() {
  static bool connected=false;
  static uint32_t last_ping=0,last_sync=0;
  if(!connected) {
    disable_commands();
    if(rmw_uros_ping_agent(100,1)==RMW_RET_OK) {
      connected=create_entities();
      if(!connected) destroy_entities();
      last_ping=last_sync=millis();
    }
    delay(100); return;
  }
  if(uint32_t(millis()-last_ping)>500) {
    last_ping=millis();
    uint32_t last_command;
    portENTER_CRITICAL(&lock); last_command=last_command_ms; portEXIT_CRITICAL(&lock);
    if(transport_health.needs_ping(millis(),last_command,COMMAND_TIMEOUT_MS)) {
      const uint32_t started=micros();
      const bool success=rmw_uros_ping_agent(50,1)==RMW_RET_OK;
      max_ping_us=std::max(max_ping_us,uint32_t(micros()-started));
      if(!success) clear_commands();
      if(transport_health.ping_lost(success)) {disconnect_reason=1; ++reconnect_count; destroy_entities(); connected=false; return;}
    }
  }
  if(uint32_t(millis()-last_sync)>10000) {
    last_sync=millis();
    const uint32_t started=micros();
    const rmw_ret_t result=rmw_uros_sync_session(100);
    max_sync_us=std::max(max_sync_us,uint32_t(micros()-started));
    if(result!=RMW_RET_OK) {
      clear_commands();
      if(transport_health.sync_lost(false)) {disconnect_reason=2; ++reconnect_count; destroy_entities(); connected=false; return;}
      // Keep publishing with the last synchronized epoch and retry shortly.
      // Incoming commands still have the independent 250 ms stamp/watchdog check.
      last_sync=millis()-9500;
    } else transport_health.on_sync_success(millis());
  }
  const uint32_t started=micros();
  rcl_ret_t rc=rclc_executor_spin_some(&executor,RCL_MS_TO_NS(2));
  max_spin_us=std::max(max_spin_us,uint32_t(micros()-started));
  if(rc!=RCL_RET_OK && rc!=RCL_RET_TIMEOUT) {disconnect_reason=3; ++reconnect_count; destroy_entities(); connected=false;}
  delay(1);
}
