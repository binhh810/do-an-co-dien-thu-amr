# Robot AMR differential drive thật — ROS 2 Jazzy

**Bản chạy hiện tại 05/12/2026:** xem [3 launch và khôi phục source](docs/LAUNCH_AND_RESTORE_VI.md)
và [logic lidar/YOLO độc lập](docs/NEW_OBSTACLE_INSPECTION.txt). Các ghi chú
phía dưới có thông số lịch sử; cấu hình runtime là `robot_nav.yaml`, odometry
hiện dùng encoder_odometry.py, không chạy EKF.


Dự án mở rộng trong `src/diff_drive_robot`, Ubuntu 24.04 / ROS 2 Jazzy.
Phần mô phỏng `my_robot_description` vẫn chạy bằng launch cũ. Robot thật dùng
`diff_drive_bringup`, không chạy cùng lúc với Gazebo/display launch trên cùng ROS domain.

## Cấu hình đã biết và phần cần hiệu chỉnh

- Raspberry Pi 4: Ubuntu 24.04 **64-bit**, ROS 2 Jazzy; ESP32 DevKit 38 chân qua USB serial.
- Laptop: Ubuntu 24.04, Jazzy; Pi và laptop cùng LAN/Wi-Fi, đồng bộ giờ.
- Hai động cơ DC 33 vòng/phút; encoder hiệu chuẩn theo góc người dùng xác nhận ngày 04/12/2026: **trái 10862, phải 10899 count/vòng bánh** (giải mã A/B ×4).
- Bánh đường kính 65 mm => bán kính 0.0325 m.
- DXF `docs/chassis_diff_drive.dxf`: `$INSUNITS=4` (mm), khung 220 × 250 mm.
- Khoảng cách tâm bánh **khoảng 250 mm** theo người dùng 04/12/2026, thay giá trị DXF ước lượng cũ 225 mm.
- Xe thực tế có hai bánh chủ động phía trước và bánh phụ phía sau. `base_footprint` nằm tại hình chiếu
  trung điểm trục chủ động; x hướng đầu camera, y hướng trái, z hướng lên.
  Vị trí tâm thân và cảm biến trong YAML vẫn cần đo lại theo bố trí thực tế này.
- Số đo người dùng ngày 04/12: tâm lidar sau trục bánh 50 mm, cửa sổ quét cao 130 mm;
  IMU trước trục 25 mm, cao 70 mm; cả hai nằm giữa theo chiều ngang.
  `base_link` cao bằng bán kính bánh 32.5 mm nên `laser_xyz=[-0.05,0,0.0975]`,
  `imu_xyz=[0.025,0,0.0375]`. Hướng lắp cảm biến (`rpy`) vẫn cần kiểm tra thực tế.
  Camera cao khoảng 100 mm, chưa có vị trí/góc đủ để đặt TF camera.
- Ban đầu Pi và motor dùng chung pin 3S, công tắc tổng cắt cả Pi.
  Lượt chuẩn bị SLAM tối 04/12 dùng nguồn chính hãng riêng cho Pi.
  Hai giây thử kê bánh trước đó chưa xác nhận độ ổn định dưới tải.
- Thử lidar 04/12: yêu cầu `frequency=5.0` nhưng đo thực tế khoảng 12.14 Hz,
  chu kỳ quét khoảng 82 ms với profile dự án. Người dùng báo trước đây YAML hãng
  có tác dụng; đang kiểm tra riêng `ydlidar_ros2_driver/params/X3.yaml` và cách nạp
  file, chưa kết luận rằng mọi bản driver/cấu hình đều không điều chỉnh được tốc độ.
- Vị trí lidar/IMU, cao thân, khối lượng, thông số PID, covariance và footprint là giá trị ban đầu.
  Cập nhật theo lắp ráp; footprint trong `config/nav2.yaml` phải bao cả lốp và phần nhô ra.
- Điện áp/dòng kẹt trục động cơ chưa có thông tin. Kiểm tra khả năng chịu dòng/tản nhiệt L298N
  trước khi cấp nguồn. Bộ này không có đo dòng hoặc bảo vệ kẹt cơ bằng phần mềm.

Không giả lập encoder từ lệnh vận tốc trên robot thật: odometry dùng encoder phản hồi.
`robot.yaml:hardware_confirmed` và firmware `HARDWARE_CONFIRMED` mặc định false.
Sau khi kiểm tra đấu dây, nguồn, chiều encoder và các kích thước, đổi cả hai thành true.
Kiểm tra phần mềm ban đầu dùng dữ liệu giả lập. Kết quả triển khai Pi/ESP32/lidar
và các lệnh chạy theo cổng USB thực tế nằm trong `docs/PI_SETUP.md`.

![Kích thước DXF và tâm bánh tạm tính](docs/chassis_dimensions.png)

## Phân chia chương trình

```mermaid
flowchart LR
  N["Laptop: SLAM / AMCL + Nav2 / RViz"] -->|Twist /cmd_vel| P["Pi: stamper + ros2_control"]
  P -->|"rad/s, Vector3Stamped"| A["micro-ROS Agent USB serial"]
  A --> E["ESP32: PID 100Hz + watchdog"]
  E --> D["L298N → hai động cơ"]
  D -->|"Encoder A/B"| E
  E -->|"JointState + Imu"| A
  A --> P
  P --> K["EKF: encoder + gyro z → /odom, TF"]
  K --> N
  L["YDLIDAR X3 USB → Pi"] -->|/scan| N
```

TF: `map → odom` do SLAM **hoặc** AMCL; `odom → base_footprint` chỉ EKF;
`base_footprint → base_link → bánh/laser_frame/imu_link` do robot_state_publisher.
Controller tắt `enable_odom_tf`, tránh hai nguồn phát cùng TF.
MPU6050 chỉ cung cấp gyro/accelerometer; không tạo yaw tuyệt đối hoặc quaternion giả.
EKF chỉ fuse gyro z, không fuse gia tốc thô; đứng yên khoảng 2 giây lúc bật ESP32 để lấy bias gyro.

## Đấu dây (theo nhãn GPIO, không theo số thứ tự chân header)

Áp dụng ESP32-WROOM DevKit 38 pin. Bảng chân cập nhật ngày 04/12/2026:
người dùng xác nhận hai kênh trước đây bị đảo trái/phải. Trái/phải tính theo hướng xe tiến;
kênh B của L298N nối bánh trái, kênh A nối bánh phải. Không cần đổi dây vật lý.
Thử quay tiến ngày 04/12 xác nhận dấu encoder trái -1, phải +1;
giữ dấu motor cả hai +1. Số đếm/vòng và kích thước bánh vẫn cần đo hiệu chuẩn.
GPIO36 thường ghi VP/SVP; GPIO39 thường ghi VN/SVN trên board.

| Thiết bị | ESP32 GPIO |
|---|---:|
| L298N ENA, bánh phải (bỏ jumper ENA) | 14 |
| L298N IN1 / IN2, bánh phải | 26 / 27 |
| L298N ENB, bánh trái (bỏ jumper ENB) | 32 |
| L298N IN3 / IN4, bánh trái | 25 / 33 |
| Encoder trái A / B | 35 / 39 |
| Encoder phải A / B | 34 / 36 |
| MPU6050 SDA / SCL | 21 / 22 |
| MPU6050 AD0 | GND, địa chỉ 0x68 |
| RUN_LOOP (NC stop loop xuống GND) | 23 |
| Pi ↔ ESP32 | USB data |
| YDLIDAR ↔ Pi | USB adapter đúng loại lidar |

- Encoder đưa vào ESP32 phải ở mức **3.3 V**. Nếu encoder xuất push-pull 5 V, dùng chuyển mức.
  GPIO34/35/36/39 không có pull-up nội; encoder open-collector cần điện trở kéo lên 3.3 V.
- MPU6050 và các pull-up I2C dùng mức 3.3 V; trục IMU đặt x trước, y trái, z lên,
  hoặc sửa `imu_rpy` trong `robot.yaml` theo hướng lắp.
  Gắn IMU chắc trên phần khung cứng, gần tâm trục hai bánh, tránh sát động cơ/driver
  và dây nguồn công suất. Không để module rung/lắc trên dây hoặc đệm quá mềm.
  Đo tọa độ tâm cảm biến so với `base_link` để cập nhật `imu_xyz`; giá trị hiện tại
  `[0, 0, 0.08]` m chỉ là vị trí tạm. Với EKF hiện chỉ dùng gyro z, độ cứng và
  hướng trục quan trọng hơn việc đặt đúng tuyệt đối tại tâm quay.
- Nguồn động cơ vào L298N theo đúng điện áp motor; Pi dùng bộ hạ áp 5 V ổn định riêng đủ dòng.
  Không cấp motor từ chân 5 V/3.3 V Pi, không lấy nguồn Pi từ regulator nhỏ trên L298N.
  Nối chung mass nguồn điều khiển/driver. Chú ý jumper 5V-EN của từng module L298N.
- GPIO23 dùng pull-up 3.3 V ngoài; khi cho chạy, vòng tiếp điểm đóng nối xuống GND.
  Ngắt vòng hoặc đứt dây thì PWM về 0. Nút dừng khẩn phần cứng phải cắt nguồn motor độc lập MCU.
- Không mở Serial Monitor cùng lúc micro-ROS Agent. Cổng serial chỉ mang XRCE-DDS, không in debug.

## Cài ROS packages trên Pi và laptop

```bash
sudo apt update
sudo apt install ros-jazzy-ros2-control ros-jazzy-ros2-controllers \
  ros-jazzy-robot-localization ros-jazzy-xacro ros-jazzy-robot-state-publisher \
  ros-jazzy-slam-toolbox ros-jazzy-navigation2 ros-jazzy-nav2-bringup \
  ros-jazzy-teleop-twist-keyboard ros-jazzy-rviz2 python3-colcon-common-extensions \
  python3-rosdep python3-venv python3-yaml chrony
```

Đồng bộ giờ Pi/laptop (chrony/NTP), kiểm tra `chronyc tracking`.
Dùng cùng ROS domain mặc định **0** cho cả Pi, laptop và firmware/agent.

```bash
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=0
unset ROS_LOCALHOST_ONLY
export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
cd ~/ros2_ws
colcon build --symlink-install --packages-select my_robot_description diff_drive_hardware diff_drive_bringup
source install/setup.bash
```

Sao chép đúng các package nguồn sang workspace Pi và build tại Pi; không sao chép thư viện
đã build x86 từ laptop sang ARM. Firewall/router phải cho DDS discovery và data qua LAN.

### Driver YDLIDAR (ngoài repository này)

Cài SDK và driver từ nhà sản xuất, chọn nhánh ROS2 tương thích Jazzy:
https://github.com/YDLIDAR/YDLidar-SDK
https://github.com/YDLIDAR/ydlidar_ros2_driver

Ví dụ build SDK vào prefix riêng trên Pi (không cần ghi `/usr/local`):

```bash
mkdir -p ~/robot_deps
cd ~/robot_deps
git clone https://github.com/YDLIDAR/YDLidar-SDK.git
cmake -S YDLidar-SDK -B sdk-build -DCMAKE_INSTALL_PREFIX="$HOME/robot_deps/ydlidar-install" -DBUILD_SHARED_LIBS=ON
cmake --build sdk-build -j2
cmake --install sdk-build
python3 ~/ros2_ws/src/diff_drive_robot/deploy/fix_ydlidar_sdk_config.py
cd ~/ros2_ws/src
git clone --branch humble https://github.com/YDLIDAR/ydlidar_ros2_driver.git
cd ~/ros2_ws
export CMAKE_PREFIX_PATH="$HOME/robot_deps/ydlidar-install:$CMAKE_PREFIX_PATH"
export LD_LIBRARY_PATH="$HOME/robot_deps/ydlidar-install/lib:$LD_LIBRARY_PATH"
colcon build --symlink-install --packages-select ydlidar_ros2_driver
source install/setup.bash
```

Giữ các export SDK trong terminal chạy lidar. X3 thường có khác biệt với X3 Pro;
`config/lidar.yaml` là cấu hình 115200 baud/4 kHz/8 m theo thiết bị đo thực tế trên Pi, cần kiểm tra đúng model
và adapter. Cho phép thay toàn bộ bằng `lidar_params:=/path/vendor.yaml`.
Kết quả kiểm tra thiết bị thật, gồm dữ liệu thô và ROS scan, được ghi riêng trong `docs/PI_SETUP.md`.

## Build/nạp firmware ESP32

```bash
python3 -m venv ~/.platformio/penv
source ~/.platformio/penv/bin/activate
pip install platformio
cd ~/ros2_ws/src/diff_drive_robot/firmware/esp32_micro_ros
pio run
# Trước upload: tắt riêng nguồn motor, giữ Pi bật và kê chắc hai bánh:
pio run -t upload --upload-port /dev/ttyUSB0
```

Bản biên dịch sẵn nằm trong `firmware/esp32_micro_ros/artifacts/`, kèm SHA-256/offset trong `manifest.json`.
Bản này khóa PWM (`HARDWARE_CONFIRMED=false`) để kiểm tra encoder/IMU trước. Muốn chạy motor cần sửa cấu hình và build lại.

Thử bánh kê cao có giám sát: build với `ROBOT_BENCH_TEST=1` (cờ biên dịch
`-DROBOT_BENCH_TEST=1`). Chế độ này giới hạn PWM 200/255 và tốc độ đặt 1 rad/s;
ESP32 tự cắt sau tối đa 3 giây giữ lệnh liên tục; cần lệnh 0 để bắt đầu lượt mới.
không xác nhận hình học/encoder cho chạy xe dưới đất. Build mặc định vẫn khóa motor.
Binary thử lưu riêng, không thay bộ binary mặc định trong `artifacts`.
Topic `/esp32/status` (`std_msgs/UInt32`) hỗ trợ chẩn đoán: bit 0 cho phép motor
trong bản build, bit 1 GPIO23 LOW, bit 2 IMU khởi tạo được, bit 3 transport sẵn sàng,
bit 4 lệnh mới, bit 5 đồng bộ thời gian. Bit 8–11 là mức A/B trái rồi A/B phải;
bit 16–23 và 24–31 là PWM trái/phải. PWM khác 0 không tự xác nhận motor đang quay.

Chế độ kiểm tra điện riêng `-DROBOT_BENCH_PWM_TEST=1` bỏ PID, ánh xạ lệnh
[-1, 1] sang PWM [-255, 255] và giới hạn mỗi lượt lệnh liên tục tối đa 0,3 giây
ngay trong ESP32. Bit 6 của `/esp32/status` nhận diện bản thử này. Chỉ dùng khi
kê bánh, có người quan sát/ngắt nguồn; không dùng cho điều khiển vận tốc hay odom.
Có thể đặt `-DROBOT_BENCH_PWM_MAX_MS=2200` cho bài thử có giám sát 2 giây;
mặc định vẫn 300 ms, giới hạn biên dịch tối đa 5000 ms. Watchdog mất lệnh vẫn 250 ms.

Sửa `include/robot_config.h`: GPIO, chiều motor/encoder, PID, `HARDWARE_CONFIRMED`.
`LEFT_COUNTS_PER_WHEEL_REV=10862`, `RIGHT_COUNTS_PER_WHEEL_REV=10899`: trái 11164 count / 370°, phải 11505 count / 380°, tính cả quay trớn theo góc người dùng xác nhận. Firmware đổi từng bánh sang rad và rad/s trước khi gửi `/esp32/wheel_states`; ros2_control/EKF/SLAM dùng dữ liệu đã đổi, không chia hệ số encoder lần nữa. Đây là hiệu chuẩn góc bằng mắt; kiểm tra quãng đường thực tế khi thử trên sàn. Các số 2100 trước đó đã được thay thế.
`LEFT_ENCODER_SIGN`, `RIGHT_ENCODER_SIGN` phải cho vị trí tăng khi bánh quay đưa xe tiến;
đổi motor sign khi cần, không dùng PID để bù dấu sai.

PWM 20 kHz, PID 100 Hz, giới hạn 200/255; max wheel 3.4 rad/s (~32.5 RPM).
Thông số PID bench sau hiệu chuẩn encoder 04/12 (`ROBOT_BENCH_TEST=1`):
`KP=20, KI=20, KD=0, KFF=25, KS=125`, hỗ trợ khởi động PWM 200 tối đa 120 ms.
`KS` chỉ tác động khi có lệnh khác 0; watchdog/RUN_LOOP/lệnh 0 vẫn cắt hoàn toàn PWM.
Đã thử riêng từng bánh và cả hai trong 2.8 giây tại lệnh 1 rad/s:
trái riêng 0.929, phải riêng 1.011; cùng chạy trái 0.918, phải 0.987 rad/s.
Người dùng xác nhận cả hai quay liên tục, đúng chiều tiến. Mất lệnh: PWM bằng 0
trong cửa sổ kiểm tra sau 350 ms; Pi không báo sụt áp và boot ID không đổi.
Đây là kết quả kê bánh ở một tốc độ tiến, chưa xác nhận dưới tải, chiều lùi hay quay tại chỗ.
Bản thường vẫn khóa motor và giữ gain khởi đầu `KP=25, KI=30, KD=0, KFF=35, KS=0`.

MPU6050 dùng DLPF_CFG=6 (gyro/accel 5 Hz, trễ cảm biến khoảng 19 ms), publish 50 Hz.
Đo đứng yên với lidar quay: độ lệch chuẩn gyro Z giảm từ khoảng 0.0216 xuống
0.00821 rad/s sau khi đổi DLPF 42 Hz sang 5 Hz. Đây là lọc tín hiệu, không giảm rung cơ khí;
không dùng kết quả đứng yên thay cho kiểm tra hướng trục, hiệu chuẩn hay thử động.
Tốc độ tuyến tính ban đầu 0.06 m/s, quay 0.4 rad/s; chỉnh trong `robot.yaml` và `nav2.yaml`
sau khi thử dưới tải. Với bán kính 32.5 mm và 33 RPM, lý thuyết tối đa khoảng 0.112 m/s.
Không đặt Nav2 chạy 0.3–0.5 m/s với bộ truyền này.

Firmware dùng Arduino ESP32 2.x qua PlatformIO espressif32 6.10.0, micro-ROS Jazzy.
Baud XRCE-DDS **921600** (khác baud lidar 115200). Encoder/IMU publish 50 Hz.
PID chạy task riêng; timeout lệnh 250 ms hoặc RUN_LOOP hở thì PWM về 0 ngay cả khi ROS bị kẹt.
Agent mất kết nối sẽ tự tạo lại entities. Pi từ chối feedback quá 300 ms và lỗi activation nếu
không có feedback; không tự giả lập số đo.

Sửa timeout encoder ngày 05/12/2026: firmware không hủy phiên chỉ vì một ping
50 ms bị trễ; ưu tiên kiểm tra lưu lượng lệnh hợp lệ, đọc serial có giới hạn thời
gian và giữ watchdog motor 250 ms. Chi tiết chẩn đoán, telemetry và bộ kiểm thử:
[docs/ENCODER_TIMEOUT.md](docs/ENCODER_TIMEOUT.md).

## Chạy trên Pi — mỗi khối một terminal

Hai CP2102 đang dùng có cùng serial nên không phân biệt được bằng `by-id`.
Dùng đường dẫn `by-path` đã kiểm tra trong `deploy/ports.env`; ESP32 ở nhánh 1.1,
lidar ở nhánh 1.3. Kiểm tra lại mapping nếu đổi cổng USB. Đặt quyền dialout rồi
đăng xuất/đăng nhập nếu cần:

```bash
sudo usermod -aG dialout "$USER"
```

1. Agent (cài micro_ros_agent từ source bằng micro_ros_setup hoặc dùng container):

```bash
# Nạp môi trường, profile DDS và cổng đã kiểm tra:
source ~/ros2_ws/src/diff_drive_robot/deploy/robot_env.sh
source ~/ros2_ws/src/diff_drive_robot/deploy/ports.env
ros2 run micro_ros_agent micro_ros_agent serial --dev "$ESP32_PORT" -b 921600 -v4
# Hoặc Docker đã cài trên Pi:
docker run --rm -it --network host --device "$ESP32_PORT":/dev/esp32 \
  -v "$FASTRTPS_DEFAULT_PROFILES_FILE":/etc/robot/dds_udp.xml:ro \
  -e FASTRTPS_DEFAULT_PROFILES_FILE=/etc/robot/dds_udp.xml \
  microros/micro-ros-agent:jazzy serial --dev /dev/esp32 -b 921600 -v4
```

2. Lidar:

```bash
~/ros2_ws/src/diff_drive_robot/deploy/start_lidar.sh
```

3. Đợi ESP32 có feedback, rồi bật ROS control/EKF (sau khi đã xác nhận cấu hình):

```bash
ros2 topic echo /esp32/wheel_states --once
ros2 launch diff_drive_bringup robot.launch.py
```

Không chạy thêm joint_state_publisher_gui trên robot thật: `/joint_states` do broadcaster
của ros2_control phát. Nếu firmware reset, dừng bringup rồi khởi động lại để tái khởi tạo
controller và EKF; không tiếp tục dùng gốc encoder cũ sau reset.

## Chạy trên laptop

Source workspace và export ROS giống Pi; trước tiên kiểm tra `ros2 topic hz /scan`,
`ros2 topic hz /esp32/wheel_states`, `ros2 topic echo /odom --once`.

RViz cho robot thật:

```bash
rviz2 -d ~/ros2_ws/src/diff_drive_robot/diff_drive_bringup/rviz/robot.rviz
```

Điều khiển tay, click terminal trước khi bấm i/j/l/,/k:

```bash
ros2 run teleop_twist_keyboard teleop_twist_keyboard --ros-args \
  -p speed:=0.05 -p turn:=0.2 -p stamped:=false -p repeat_rate:=10.0 -p key_timeout:=0.3
```

`/cmd_vel` là Twist; node stamper chuyển từng lệnh sang TwistStamped cho controller Jazzy.
Không chạy teleop và Nav2 cùng lúc: dự án chưa có bộ phân quyền ưu tiên cmd_vel.

### SLAM tạo bản đồ

```bash
ros2 launch diff_drive_bringup slam.launch.py
# Chạy teleop đi chậm quanh phòng; RViz đổi Fixed Frame sang map sau khi có map.
mkdir -p ~/ros2_ws/maps
ros2 run nav2_map_server map_saver_cli -f ~/ros2_ws/maps/room
```

Tắt SLAM và teleop trước khi chạy AMCL + Nav2 trên map đã lưu:

```bash
ros2 launch diff_drive_bringup navigation.launch.py map:=/home/binhh/ros2_ws/maps/room.yaml
# RViz Nav2 đầy đủ có nút 2D Pose Estimate và Nav2 Goal:
ros2 launch nav2_bringup rviz_launch.py
```

Set initial pose đúng vị trí thực rồi gửi goal. Nâng tốc độ sau khi đã hiệu chuẩn odometry,
footprint, scan, TF, kiểm tra dừng khi mất lệnh/mất agent và vật cản.

## Hiệu chuẩn và test theo thứ tự

1. Cắt nguồn motor, quay từng bánh một vòng: delta `position` trên `/esp32/wheel_states`
   phải ~6.283 rad, cùng chiều tiến dương. Nếu lệch hệ số, chỉnh LEFT_COUNTS_PER_WHEEL_REV và RIGHT_COUNTS_PER_WHEEL_REV tương ứng.
2. Nâng bánh khỏi đất, kiểm tra RUN_LOOP, lệnh tiến rất nhỏ và chiều hai bánh.
   Lệnh dương nhưng encoder âm sẽ làm PID tăng công suất sai; dừng ngay và sửa sign.
3. Tuning KP/KI/KFF riêng theo tải thực; số đặt ban đầu chưa là PID đã tối ưu.
4. Test đi 1 m thẳng, hiệu chỉnh bán kính hiệu dụng; quay đúng 360 độ, chỉnh wheel_separation.
   Thay kích thước trong robot.yaml rồi restart bringup. Khoảng cách hiện tại 250 mm do người dùng cung cấp gần đúng.
5. Kiểm tra gyro z khi quay trái dương, bias khi đứng yên gần 0; calibrate tại chỗ yên tĩnh.
6. Kiểm tra `ros2 run tf2_ros tf2_echo odom laser_frame`; chỉ một nguồn TF odom→base.
7. Đóng terminal teleop hoặc ngắt agent: động cơ phải dừng; controller báo lỗi khi mất encoder.
8. Kiểm tra `/scan` đúng hướng, không chứa thân xe; mới chạy SLAM và Nav2.

Test phần mềm không cần phần cứng, trên ROS domain riêng:

```bash
export ROS_DOMAIN_ID=91
ros2 launch diff_drive_bringup robot.launch.py mock:=true
# Terminal khác, cũng domain 91:
python3 ~/ros2_ws/src/diff_drive_robot/tests/check_mock_motion.py
```

`mock` chỉ kiểm tra controller/EKF/timeout, không mô phỏng vật lý hay cảm biến.
`tests/emulate_esp32.py` dùng kiểm tra plugin ROS, không chạy chung domain robot thật.
`tests/synthetic_scan.py` chỉ dùng smoke test SLAM/Nav2, không dùng trên robot thật.

## Nguồn giao diện

- ros2_control Jazzy diff drive: https://control.ros.org/jazzy/doc/ros2_controllers/diff_drive_controller/doc/userdoc.html
- micro-ROS PlatformIO: https://github.com/micro-ROS/micro_ros_platformio
- micro-ROS Agent: https://github.com/micro-ROS/micro-ROS-Agent
- Driver lidar: https://github.com/YDLIDAR/ydlidar_ros2_driver
- X3/X3 Pro: https://github.com/YahboomTechnology/EAI-X3-X3ProLidar

Xem `docs/VALIDATION.md` cho những phần đã chạy kiểm tra và những giới hạn còn lại.


### Thử tiến trên sàn ngày 04/12/2026

Dùng bản giám sát `ROBOT_FLOOR_TEST=1`: PID kê bánh ở trên, giới hạn 1 rad/s,
PWM tối đa 200, giới hạn một lệnh liên tục 18 giây; watchdog 250 ms vẫn hoạt động.
Bản mặc định vẫn khóa motor. Cấu hình thử riêng không thay `hardware_confirmed` mặc định.
Đã chạy qua ros2_control với lệnh 0.0325 m/s, ngắt lệnh tại 0.45 m theo encoder:
cuối lượt odom ~0.4589 m, yaw encoder ~0.0451 rad; PWM cuối 0, Pi không báo sụt áp/reset.
Đây là quãng đường suy ra từ bán kính giả định 32.5 mm, đang chờ đo quãng đường thực tế.
Đã chuyển Fast DDS sang ASYNCHRONOUS trong robot_env.sh sau lỗi write chặn vòng điều khiển
~330 ms. Sau đổi, đo đứng yên 12 giây: khoảng ngắt odom tối đa 42 ms; lượt chạy hoàn tất.
Node thử phải đợi dữ liệu mới ổn định trước khi phát lệnh, không dựa vào chờ cố định 3 giây.


Hiệu chỉnh quãng đường sau khi chuyển xe sang sàn khác: odom 0.45918 m,
người dùng đo khoảng 0.48 m và lệch trái khoảng 4°. Cập nhật bán kính lăn hiệu dụng
thành 0.03397332 m (+4.533%), giữ khoảng cách hai bánh 0.25 m và giữ cao cảm biến
so với mặt đất. Encoder vẫn trái 10862, phải 10899 count/vòng; không chỉnh đồng thời
hệ số encoder để tránh nhân hiệu chỉnh hai lần. Cần đo lại một lượt độc lập.


Kiểm tra hướng lidar 04/12/2026: hộp đặt trước xe khoảng 50 cm xuất hiện
ở góc scan ±180°, khoảng cách 0.54–0.58 m. Nhấc hộp ra, các tia cùng góc
trở về nền xa 2.3–2.9 m. Đã đặt `laser_rpy: [0, 0, pi]` trong TF,
không đảo dấu motor/encoder và không xoay dữ liệu scan thêm lần nữa.
Bản đồ tạm có TF cũ được khởi động lại; cần thử chuyển động xác nhận sau sửa.


Lượt xác nhận sau sửa lidar: tiến khoảng 20 cm với SLAM đang chạy.
Encoder 0.20009 m, vị trí trong map dịch 0.19995 m; graph tăng 1 lên 2 nút,
ô bản đồ đã biết tăng 1150 lên 2642. PWM cuối 0, Pi không báo sụt áp/reset.
Đã xác nhận bước đầu chuyển động tiến ngắn; chưa kiểm tra quay, lùi hoặc đóng vòng.


Kiểm tra trái/phải lidar bằng hộp trước-trái: với `inverted=false`,
điểm hộp có base X dương nhưng base Y âm, xác nhận scan bị phản chiếu ngang.
Đổi `inverted=true`, giữ `reversion=false` và TF lidar yaw=pi. Cùng vị trí hộp,
các điểm chuyển sang base X dương, base Y dương (đúng trước-trái);
115 scan liên tiếp có đúng 330 điểm. Đã khởi động lại bản đồ tạm để bỏ dữ liệu phản chiếu cũ.
Không thay GPIO, dấu motor hoặc dấu encoder. Kết quả chuyển động trước khi sửa
handedness chỉ xác nhận trục tiến; cần kiểm tra quay sau cấu hình cuối này.


Mô hình thật đã sửa bố trí hai bánh chủ động ở phía trước, caster phía sau:
trục bánh tại X=0, tâm thân X=-0.05 m, caster X=-0.14 m (hình học ước lượng).
Footprint Nav2 đổi theo chiều thân phía sau, X từ -0.185 đến +0.085 m;
cần đo lại kích thước bao ngoài trước khi chạy Nav2. Không thay mốc odom,
chiều điều khiển, dấu encoder hoặc TF cảm biến trong lần sửa mô hình này.


Sửa TF bánh mất khi controller inactive: trên phần cứng thật robot_state_publisher
nhận JointState trực tiếp từ `/esp32/wheel_states`; mock vẫn nhận `/joint_states`.
Không tạo số đo giả hoặc static TF cho joint quay. Kiểm tra trên laptop sau sửa:
left/right wheel TF nối tới map, tuổi mẫu ~41 ms, hai controller active, PWM 0.
Controller từng bị ngắt do encoder timeout sau write chặn ~288 ms;
việc tách TF không chứng minh đã giải quyết hoàn toàn lỗi trễ vòng điều khiển.


PID trial 05/12/2026 (chưa thử chuyển động): trái KP25 KI30 KD0 KFF25 KS129;
phải giữ KP20 KI20 KD0 KFF25 KS125. Gain theo từng bánh, chỉ trong bench/floor
build. Bản floor thử lưu ở robot_backups/pid_adjustment_20261205; artifacts/firmware.bin
vẫn là bản mặc định khóa motor trước chỉnh này. File ZIP 04/12 là snapshot cũ.


### New obstacle inspection (2026-12-05)

The custom YOLO/approach coordinator is described in [docs/NEW_OBSTACLE_INSPECTION.txt](docs/NEW_OBSTACLE_INSPECTION.txt). It compares current lidar with the saved baseline, inspects only newly added static objects, and publishes label/map coordinates on `/patrol/object_alert`. Real automatic association remains gated by camera calibration; default operation is dry-run with an explicit start service. Current communications use public ROS domain1 and private ESP32 domain0. Source `deploy/robot_env.sh` on both machines; do not reuse older hard-coded domain0 navigation commands.
