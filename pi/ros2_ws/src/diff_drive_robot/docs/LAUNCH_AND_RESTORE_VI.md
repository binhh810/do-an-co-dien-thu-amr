# Chạy robot và khôi phục gói source (05/12/2026)

Ba launch dưới đây chạy trên **laptop** và chọn một chế độ mỗi lần.
SLAM và AMCL không được chạy cùng lúc vì cùng phát TF map → odom.
Launch không tự phát lệnh quay định vị; đặt vị trí hiện tại bằng **2D Pose Estimate**.
Nav2 chờ AMCL/TF/odom hợp lệ rồi mới khởi động phần navigation (tối đa 600 giây).
Nếu robot đã đổi vị trí, không dùng lại pose cũ.

## Phần chung trên Pi

Mở từng tiến trình một lần, không mở trùng:

```bash
cd ~/ros2_ws
source src/diff_drive_robot/deploy/robot_env.sh
bash src/diff_drive_robot/deploy/start_agent.sh
```

Terminal Pi thứ hai (không reset/nạp ESP32 khi motor bật):

```bash
source ~/ros2_ws/src/diff_drive_robot/deploy/robot_env.sh
ros2 launch diff_drive_bringup robot.launch.py robot_config:=$HOME/ros2_ws/src/diff_drive_robot/diff_drive_bringup/config/robot_nav.yaml
```

Terminal Pi thứ ba:

```bash
bash ~/ros2_ws/src/diff_drive_robot/deploy/start_lidar.sh
```

Chỉ khi cần nhận dạng, thêm camera trên Pi:

```bash
bash ~/ros2_ws/src/diff_drive_robot/deploy/start_inspection_camera.sh --ros-args -p calibration_file:=$HOME/ros2_ws/camera_calibration/phone_10mm/camera.yaml -p image_rotation:=0
```

## 1. SLAM tạo map

Trên laptop:

```bash
source ~/ros2_ws/src/diff_drive_robot/deploy/robot_env.sh
ros2 launch diff_drive_bringup slam_mapping.launch.py
```

Điều khiển xe bằng teleop riêng; launch này chỉ tạo map và mở RViz.
Lưu map bằng tên mới để giữ nguyên baseline đang dùng:

```bash
ros2 run nav2_map_server map_saver_cli -f $HOME/ros2_ws/maps/room_new
ros2 service call /slam_toolbox/serialize_map slam_toolbox/srv/SerializePoseGraph "{filename: '$HOME/ros2_ws/maps/room_new'}"
```

## 2. Chạy riêng AMCL và Nav2

Dừng SLAM trước. Trên laptop:

```bash
source ~/ros2_ws/src/diff_drive_robot/deploy/robot_env.sh
ros2 launch diff_drive_bringup nav2_only.launch.py map:=$HOME/ros2_ws/maps/room_20261205.yaml
```

Đặt **2D Pose Estimate**, chờ navigation active, rồi chọn Nav2 Goal.
Dùng cấu hình RPP `nav2_rpp_speed.yaml`, vận tốc yêu cầu đường thẳng 0.1 m/s,
Nav2 vẫn giảm tốc khi quay/gần vật cản/đích. Không chạy YOLO hay inspector.

## 3. Vật cản mới → tiếp cận → YOLO → topic

Dừng launch Nav2 riêng trước vì launch này đã bao gồm Nav2 và AMCL.
Camera Pi phải chạy; laptop cần venv YOLO theo deploy/requirements-yolo.txt.

```bash
source ~/ros2_ws/src/diff_drive_robot/deploy/robot_env.sh
ros2 launch diff_drive_bringup obstacle_inspection.launch.py map:=$HOME/ros2_ws/maps/room_20261205.yaml dry_run:=false
```

Đặt pose hiện tại, chờ AMCL và Nav2 sẵn sàng, sau đó bật quy trình:

```bash
ros2 service call /inspection/start std_srvs/srv/Trigger '{}'
ros2 topic echo /patrol/object_alert --qos-durability transient_local
```

Mặc định `dry_run:=true` chỉ phát hiện/lập đường, chưa chạy xe/chụp ảnh.
Dùng `dry_run:=false` như ví dụ để chạy xe thật. Không gửi goal thủ công
trong lúc inspector tự tiếp cận. Dừng quy trình bằng:

```bash
ros2 service call /inspection/stop std_srvs/srv/Trigger '{}'
```

Tọa độ chốt từ điểm gần lidar nhất trong cụm vật mới; tới goal mới chụp YOLO.
Hai logic độc lập; nhãn chọn từ hộp duy nhất chứa tâm ảnh, confidence >=0.5.
Không thấy hoặc nhiều hộp cùng che tâm thì xuất unknown/ambiguous.
Chi tiết và ý nghĩa timestamp/provenance: NEW_OBSTACLE_INSPECTION.txt.
Ảnh kết quả: /inspection/annotated/compressed. Tọa độ ban đầu:
/inspection/lidar_target. Nhãn + tọa độ: /patrol/object_alert.
`result_file:=/absolute/path/new.jsonl` đổi file lưu; cùng baseline và file cũ
sẽ bỏ qua các vật đã có nhãn. `rviz:=false` nếu không cần GUI.

## Nội dung bản đóng gói

- laptop/ros2_ws/src/diff_drive_robot: source laptop, firmware ESP32,
  cấu hình, YOLO best.pt, launch, tests, tài liệu và deployment scripts.
- pi/ros2_ws/src: snapshot source thực tế trên Pi sau đồng bộ thay đổi;
  driver lidar, micro-ROS agent và các package phụ trên Pi.
- laptop/ydlidar_ws/src, laptop/YDLidar-SDK và pi/robot_deps: source SDK/
  driver phụ trợ nếu có; revisions và môi trường trong inventory/.
- maps, camera_calibration, inspection_results, validation: map đã lưu,
  calibration/ảnh thử, kết quả và báo cáo kiểm thử. Phiên bản dữ liệu từng
  máy được giữ riêng; thư mục esp32 chứa thêm binary bản đã nạp.
- SHA256SUMS kiểm tra từng file. Archive có thêm checksum riêng.

Đây là gói source và dữ liệu dự án, không phải image hệ điều hành. Không
đưa venv, build/install/log, .pio cache, .git hay cấu hình SSH vào archive.
Các dependency ROS/apt/pip/PlatformIO cần cài lại theo deploy scripts,
requirements và inventory. Build lại đúng kiến trúc laptop x86_64/Pi ARM64.
Không chép install từ máy này sang máy kia.

## Khôi phục

Giải nén, kiểm tra `sha256sum -c SHA256SUMS` trong thư mục gói. Chép
laptop/ros2_ws/src/diff_drive_robot vào ~/ros2_ws/src trên laptop; dùng
pi/ros2_ws/src cho Pi. Chép map, calibration đúng đường dẫn như trong gói.
SDK/driver được giữ riêng theo từng máy để tránh ghi đè phiên bản khác.

Trên laptop đã có ROS2 Jazzy và các dependency trong package.xml:

```bash
cd ~/ros2_ws
source /opt/ros/jazzy/setup.bash
colcon build --base-paths src/diff_drive_robot --packages-select my_robot_description diff_drive_hardware diff_drive_bringup --symlink-install
source install/setup.bash
python3 -m venv --system-site-packages robot_deps/yolo-venv
robot_deps/yolo-venv/bin/pip install -r src/diff_drive_robot/deploy/requirements-yolo.txt
```

Trên Pi, cài dependency theo deploy/PI scripts và docs/PI_SETUP.md.
Nếu SDK giải nén không có .git, build trực tiếp thay vì bước git revision
trong build_pi.sh:

```bash
cmake -S ~/robot_deps/YDLidar-SDK -B ~/robot_deps/ydlidar-sdk-build -DCMAKE_INSTALL_PREFIX=$HOME/robot_deps/ydlidar-install -DBUILD_SHARED_LIBS=ON
cmake --build ~/robot_deps/ydlidar-sdk-build -j2
cmake --install ~/robot_deps/ydlidar-sdk-build
python3 ~/ros2_ws/src/diff_drive_robot/deploy/fix_ydlidar_sdk_config.py
source ~/ros2_ws/src/diff_drive_robot/deploy/robot_env.sh
cd ~/ros2_ws
colcon build --base-paths src --executor sequential --packages-select my_robot_description diff_drive_hardware diff_drive_bringup ydlidar_ros2_driver micro_ros_agent --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -DUAGENT_USE_SYSTEM_LOGGER=OFF
```

ESP32: project firmware/esp32_micro_ros, environment **esp32_navigation**.
Build bằng PlatformIO `pio run -e esp32_navigation`. Bản này bỏ giới hạn chạy
thử 18 giây, giữ watchdog lệnh 250 ms. Tắt riêng motor trước khi nạp firmware.
Giới hạn vận tốc phần cứng, dấu encoder và chân GPIO lấy theo file config
thực tế trong gói, không theo các ghi chú lịch sử cũ.

Kiểm thử phần mềm: `python3 tools/run_software_tests.py` trong project,
sau khi source robot_env.sh. Test dùng domain localhost 77–79, không chạy motor.
