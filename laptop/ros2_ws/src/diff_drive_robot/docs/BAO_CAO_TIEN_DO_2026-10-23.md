# BÁO CÁO TIẾN ĐỘ DỰ ÁN ROBOT DI ĐỘNG TUẦN TRA

**Ngày tổng hợp:** 23/10/2026.  
**Dự án:** `diff_drive_robot` — mở rộng từ mô hình robot vi sai sang phần cứng thật.  
**Phạm vi bằng chứng:** source, cấu hình và các lần thử đã ghi nhận ngày 19–21/10/2026.
Bản tổng hợp này không phải kết quả chạy lại phần cứng ngày 23/10.

## 1. Mục tiêu và phạm vi

Xây dựng robot hai bánh chủ động có thể tuần tra trong khu vực đã có bản đồ.
Khi phát hiện vật cản mới đứng yên, robot chọn vị trí quan sát, đến gần, dừng
và hướng camera về vật; xử lý ảnh để nhận diện và phát loại vật cùng tọa độ
trong hệ `map` qua ROS topic. Sau đó robot tiếp tục tuyến tuần tra.

Ở giai đoạn hiện tại đã xây dựng nền tảng phần mềm và kiểm tra riêng các đường
truyền/cảm biến chính. **Chưa hoàn thành hệ thống tuần tra tự hành tích hợp.**
“Bản đồ khu vực” ở đây là bản đồ chung phục vụ định vị/lập kế hoạch;
`local_costmap` của Nav2 là vùng tránh vật cản cục bộ quanh xe, không thay thế
bản đồ chung.

## 2. Phần cứng và thông số

| Thành phần | Thông số hoặc vai trò | Mức xác nhận |
|---|---|---|
| Laptop | ROS 2 Jazzy, Ubuntu 24.04; phát triển, RViz, SLAM/Nav2 | Đã sử dụng để build/kiểm tra |
| Raspberry Pi 4 | ARM64, RAM 8 GB, Ubuntu 24.04.4 | Đã triển khai package và camera |
| ESP32 | WROOM DevKit 38 chân; chip ESP32-D0WDQ6, flash 4 MB | Đã nhận dạng và nạp firmware |
| 2 động cơ DC | Tốc độ 33 vòng/phút | Người dùng cung cấp; chưa đo dưới tải |
| Encoder | 2.000 số đếm/vòng bánh đầu ra | Người dùng cung cấp; chưa kiểm chứng trên bánh thật |
| Bánh xe | Đường kính 65 mm, bán kính 32,5 mm | Người dùng cung cấp |
| Driver động cơ | L298N | Có trong thiết kế; chưa thử công suất/động cơ |
| IMU | MPU6050 | Đã có code; chưa kiểm tra cảm biến thật |
| Lidar | Người dùng khai báo YDLIDAR X3 | Đã thử dữ liệu thật; nhãn chính xác X3/X3 Pro chưa xác minh |
| Camera CSI | Cảm biến OV5647 | Đã nhận dạng và chụp ảnh thật |
| Kích thước khung DXF | Khoảng 220 × 250 mm | Suy từ bản vẽ, chưa đo khung lắp hoàn chỉnh |
| Khoảng cách tâm bánh | 225 mm trong cấu hình | **Ước lượng**, phải đo lại |

Thông số tính toán tham khảo:

- Tốc độ thẳng lý thuyết tại 33 rpm và bánh 65 mm:
  `v = π × 0,065 × 33 / 60 ≈ 0,112 m/s`. Đây không phải tốc độ đã đo trên xe.
- Cấu hình giới hạn vận tốc thử ban đầu: 0,06 m/s; chưa xác nhận trên phần cứng.
- Theo 2.000 số đếm/vòng, quãng đường lý thuyết mỗi count khoảng 0,102 mm.
  Con số này không phải độ chính xác định vị; trượt bánh và sai hình học vẫn gây sai số.
- Chưa đủ dữ liệu xác nhận điện áp/dòng động cơ, tải trọng, thời lượng pin
  hoặc khoảng cách phanh. Không nên đưa số ước đoán vào kết quả thực nghiệm.

## 3. Kiến trúc hệ thống

### Các đường dữ liệu đã kiểm tra trên phần cứng

```mermaid
flowchart LR
    E[ESP32 firmware] <-->|USB serial 921600| A[micro-ROS Agent trên Pi]
    A -->|wheel_states 50 Hz| R[ROS graph / laptop]
    L[Lidar] -->|USB serial 115200| P[Driver lidar trên Pi]
    P -->|scan khoảng 12 Hz| S[SLAM Toolbox + RViz trên laptop]
    C[Camera OV5647] --> I[libcamera trên Pi]
    I --> J[Ảnh JPEG khi có yêu cầu]
    J --> D[OpenCV DNN trên Pi]
    D -->|patrol/object_alert| R
```

### Kiến trúc mục tiêu khi hoàn thiện xe

- ESP32: đọc encoder/MPU6050, điều khiển tốc độ từng bánh bằng PID và watchdog.
- Pi: micro-ROS Agent, ros2_control, wheel odom, EKF và các driver cảm biến.
- SLAM Toolbox tạo map; AMCL định vị trên map khi tuần tra; Nav2 điều hướng.
- Node quản lý nhiệm vụ: tuần tra → phát hiện vật mới → xác nhận đứng yên →
  chọn điểm quan sát → dừng/hướng camera → yêu cầu chụp → báo kết quả → tiếp tục.
- Ghép camera–lidar và TF để đưa vị trí vật về frame `map`.

Phân bổ SLAM/Nav2 giữa laptop và Pi sẽ cần đo tải và kiểm tra mạng khi xe chạy.
Các phiên thử hiện tại chủ yếu dùng LAN; chưa kiểm chứng tuần tra qua Wi-Fi.

## 4. Tiến độ theo hạng mục

| Hạng mục | Đã làm | Mức kiểm chứng và giới hạn |
|---|---|---|
| Mô tả robot | URDF/Xacro, hình học, frame, cấu hình RViz và launch | Kiểm tra URDF/cấu hình; hình học xe thật chưa hiệu chuẩn |
| Firmware ESP32 | micro-ROS serial, encoder, IMU, PID, watchdog | Build và nạp thành công; mới thử ESP32 qua USB |
| Giao tiếp Pi–ESP32 | Agent ARM64, JointState, đồng bộ timestamp | Có dữ liệu thật 50 Hz; không chứng minh encoder đã đo đúng |
| ros2_control | Plugin Esp32System, diff_drive_controller, joint_state_broadcaster | Qua bài thử mock và peer giả lập; chưa điều khiển bánh thật |
| Odom/EKF/TF | Đã có cấu hình và đường dữ liệu phần mềm | Qua bài thử mock; chưa có odom thật được hiệu chuẩn |
| Lidar | Driver native ARM64, nhận scan qua LAN | Đã đo scan thật và hiển thị RViz |
| SLAM | Đã dựng map tạm với scan thật | Dùng mốc odom cố định để thử; không phải SLAM có wheel odom thật |
| Nav2 + AMCL | Đã tạo cấu hình và thử khởi động | Các lifecycle node active với map/scan tổng hợp; chưa chạy xe tới goal thật |
| Camera | Driver người dùng, chụp khi có yêu cầu, xoay ảnh | Chụp thật 640×480; đã sửa vấn đề libcamera |
| Nhận diện ảnh | OpenCV DNN + MobileNet-SSD VOC20 trên Pi | 3 lần thử pipeline; chưa đánh giá độ chính xác bằng bộ dữ liệu |
| Publisher kết quả | `/patrol/object_alert` | Đã nhận JSON trên laptop; tọa độ map chưa có |
| Tuần tra và kiểm tra vật | Đã xác định kiến trúc/luồng nhiệm vụ | Chưa triển khai chuỗi tự động hoàn chỉnh |

Tại lần xác nhận đấu nối gần nhất, encoder, MPU6050 và L298N chưa nối vào ESP32.
Trong source hiện vẫn có `hardware_confirmed: false` và
`HARDWARE_CONFIRMED = false`; PWM động cơ bị khóa.

## 5. Kết quả định lượng có thể đưa vào báo cáo

### 5.1 Build và giao tiếp

- Đã build trên Pi ARM64: `my_robot_description`, `diff_drive_hardware`,
  `diff_drive_bringup`, `ydlidar_ros2_driver`, `micro_ros_agent`.
- Firmware đã build và nạp lên ESP32; RAM tĩnh 52.208/327.680 byte, flash
  379.545/1.310.720 byte theo báo cáo build. Chưa đo stack/runtime heap.
- Serial ESP32–Agent: 921.600 baud. Serial lidar: 115.200 baud.

| Đường dữ liệu | Cửa sổ đo | Số message | Tần số | Tuổi timestamp cuối mẫu |
|---|---:|---:|---:|---:|
| ESP32 `/esp32/wheel_states` → laptop | 15 s | 751 | 50,00 Hz | 0,009 s |
| Lidar `/scan` → laptop, chạy cùng ESP32 | 15 s, có thời gian discovery | 171 | 12,11 Hz | 0,137 s |

“Tuổi timestamp cuối mẫu” là chênh lệch thời điểm kiểm tra với dấu thời gian
message cuối, không phải đo latency trung bình/toàn phần của hệ thống.
Wheel_states chỉ xác nhận đường truyền và cấu trúc dữ liệu; chưa đo chuyển
động encoder vì chưa nối encoder.

### 5.2 Lidar và map

- Một cửa sổ 30 giây nhận 364 scan, khoảng 12,12 Hz.
- Scan cuối của cửa sổ đó: 330 điểm, 311 khoảng cách hợp lệ, từ 0,565 đến 4,315 m.
  Đây là khoảng cách quan sát trong cảnh thử, không phải phép đo toàn bộ dải đo thiết bị.
- Đo UART có kiểm tra checksum: khoảng 4.000,3 mẫu/giây trong một cửa sổ khoảng 6 s.
- Chế độ test map dùng số điểm cố định, đã có lần kiểm tra 74 scan đều 330 điểm.
- Đã thấy occupancy grid cập nhật với scan thật trong RViz; độ phân giải cấu
  hình 0,05 m/cell. Map tạm không lưu theo yêu cầu của người dùng.
- Chưa có số liệu sai số bản đồ so với kích thước phòng, sai số quỹ đạo hay
  chất lượng loop closure. Không dùng map tạm để khẳng định xe định vị chính xác.

### 5.3 Bộ điều khiển phần mềm

- Bài thử mock trên Pi: độ dịch chuyển theo odom 0,20645 m; vận tốc EKF cuối
  khoảng −0,00280 m/s sau khi ngừng gửi lệnh và chờ timeout.
- Đã nhận TF `odom → base_footprint` và TF bánh; hai controller active.
- Plugin phần cứng thử với ROS peer giả lập phát hiện feedback hết hạn khi peer dừng.
- Đây là số liệu kiểm tra tích hợp phần mềm, không phải quãng đường/khả năng
  phanh đo trên xe thật.
- Firmware có PID 100 Hz, feedback dự kiến 50 Hz, watchdog lệnh 250 ms.
  Các cơ chế này đã có trong code; thời gian dừng vật lý chưa kiểm chứng.

### 5.4 Camera và nhận diện trên Pi

- OV5647: chụp 45 khung RGB888 ở 640×480, khoảng 30,02 fps.
- OpenCV headless 4.10.0, NumPy 1.26.4, MobileNet-SSD VOC20 chạy trực tiếp trên Pi.
- Chụp theo yêu cầu, lấy ảnh sau giai đoạn ổn định phơi sáng rồi mới nhận diện;
  không cần duy trì nhận diện liên tục khi xe di chuyển.

| Lần thử | JPEG | Thời gian inference trên Pi | Từ yêu cầu chụp đến laptop nhận alert |
|---|---:|---:|---:|
| 1 | 45.282 byte | 393,7 ms | 2,669 s |
| 2 | 49.328 byte | 180,4 ms | 2,541 s |
| 3 | 49.291 byte | 180,7 ms | 2,554 s |

- Hai lần sau có inference trung bình khoảng 180,55 ms. Không quy đổi kết quả
  này thành FPS xử lý video liên tục vì pipeline đang chụp theo yêu cầu.
- Cả ba ảnh có kết quả `person`. Lần đầu còn thêm nhãn `dog` sai với confidence
  0,5307; hai lần sau chỉ trả `person`. Chưa thử đủ các loại vật, ánh sáng,
  khoảng cách và góc nhìn để tính precision/recall/mAP.
- Confidence 0,9999 trong một ảnh không có nghĩa độ chính xác hệ thống là 99,99%.
- Mô hình có 20 nhóm VOC; không có lớp hộp chung. Cần chọn/tập huấn mô hình
  phù hợp danh sách vật cản mục tiêu của đồ án.

### 5.5 Điều kiện chụp và nội dung thông báo

- Chế độ thường có kiểm tra odom mới, tốc độ thẳng dưới 0,01 m/s, tốc độ quay
  dưới 0,02 rad/s, đứng yên ít nhất 1 s; tiếp tục kiểm tra trong lúc chụp.
- Đã thử trường hợp thiếu odom: yêu cầu bị từ chối, không chụp ảnh.
- Ba lần chụp ảnh thật dùng chế độ bench bỏ qua xác nhận odom. Chưa thử phát
  hiện dừng/chuyển động trên bánh thật và chưa có tự động xác nhận camera hướng đúng vật.

Ví dụ rút gọn từ kết quả thực tế:

```json
{
  "image_frame": "camera_optical_frame",
  "status": "detected",
  "model": "MobileNet-SSD VOC20",
  "objects": [{"label": "person", "confidence": 0.9999,
               "bbox_xyxy": [45, 95, 601, 475]}],
  "image_size": [640, 480],
  "inference_ms": 180.7,
  "target_associated": false,
  "position_valid": false,
  "map_position": null
}
```

Các số trong `bbox_xyxy` là pixel ảnh, không phải mét trên bản đồ. Chưa biết
chắc detection nào ứng với cụm vật cản lidar, nên chưa phát tọa độ giả.
Publisher hiện là ROS message `std_msgs/String` chứa JSON; chưa có giao diện
thông báo điện thoại hay một hệ thống cảnh báo từ xa hoàn chỉnh.

## 6. Các khó khăn đã xử lý

| Vấn đề | Cách xử lý đã áp dụng | Giới hạn còn lại |
|---|---|---|
| Hai USB–UART có cùng serial `0001` | Dùng `/dev/serial/by-path`, phân biệt bằng cổng vật lý | Đổi cổng phải cập nhật cấu hình |
| Một số header ROS trên Pi sai checksum | Kiểm tra và cài lại gói lỗi, thêm bước kiểm tra trước build | Chưa xác định nguyên nhân vật lý của lỗi file |
| Lỗi liên kết YDLidar SDK | Sửa export thư mục thư viện của bản cài riêng | Theo dõi tương thích khi đổi SDK |
| Agent không tương thích logger hệ thống | Build native với bundled spdlog | Cần kiểm tra lại khi nâng phiên bản |
| VS Code SSH tải/cài server lặp lại | Thống nhất alias, đường dẫn server, khóa SSH và keepalive | Mạng/nguồn/thẻ nhớ vẫn ảnh hưởng |
| Pi nghẽn ghi thẻ nhớ/cập nhật nền | Theo dõi I/O, dùng RAM cho cache build, tránh mở nhiều phiên cài | Chưa đánh giá chạy dài với đầy đủ node |
| libcamera 0.2 bị lỗi buffer khi chụp | Build libcamera Raspberry Pi 0.3.2 riêng, giữ thư viện hệ thống | Cần duy trì script chọn đúng stack khi chạy |
| Ảnh camera ngược | Tùy chọn xoay 180° | Hiệu chuẩn camera phải theo hướng lắp cuối cùng |

## 7. Phần chưa hoàn thành và rủi ro kỹ thuật

1. **Đế robot:** đấu dây, nguồn động cơ, kiểm tra dấu encoder và chiều quay,
   hiệu chuẩn số đếm/vòng, đo khoảng cách tâm bánh, chỉnh PID dưới tải.
2. **Odom và IMU thật:** lắp MPU6050, kiểm tra trục/bias, đo sai số đi thẳng/quay,
   kiểm chứng EKF/TF với chuyển động thực.
3. **Định vị/điều hướng thật:** tạo map có odom thật, AMCL, Nav2 tới goal,
   dừng trước vật cản, phục hồi khi đường bị chặn và tuần tra nhiều điểm.
4. **Nhận diện vật mới đứng yên:** phân biệt cấu trúc sẵn có trong map với vật
   mới; theo dõi trong frame `map` để không nhầm chuyển động của xe với vật.
5. **Ghép lidar–camera:** hiệu chuẩn nội tại, biến đổi ngoại tại/TF, kiểm tra
   thời gian ảnh, ghép đúng detection với cụm lidar và tính tọa độ XY/độ bất định.
6. **Quản lý nhiệm vụ:** ngắt tuần tra, chọn điểm quan sát có thể đi tới,
   hướng camera, chờ dừng ổn định, chụp, báo một lần cho mỗi vật, rồi tiếp tục.
7. **Độ tin cậy:** giới hạn tốc độ/khoảng dừng, watchdog trên phần cứng,
   nguồn và E-stop, mất Wi-Fi, USB ngắt, nhiệt/nguồn L298N, tản nhiệt Pi.

Lidar 2D chỉ đo vật cắt qua mặt phẳng quét; vật quá thấp hoặc bị che có thể
thấy trong ảnh nhưng không có điểm lidar tương ứng. Camera đơn không tự cung
cấp khoảng cách chính xác cho mọi vật. Đây là giới hạn cần thể hiện trong bài.

## 8. Kế hoạch tiếp theo theo mốc nghiệm thu

Không gán phần trăm hoàn thành khi chưa thống nhất trọng số công việc. Có thể
báo cáo bằng các mốc có điều kiện nghiệm thu dưới đây:

| Thứ tự | Mốc cần đạt | Dữ liệu/bằng chứng cần thu |
|---|---|---|
| 1 | Động cơ–encoder–IMU chạy thật | Đồ thị tốc độ đặt/đo hai bánh; dấu, số count/vòng; bias IMU |
| 2 | Odom/EKF đủ ổn định | Sai số đi thẳng, quay và quay về điểm đầu; TF hợp lệ; các lần lặp |
| 3 | Lập map và chạy goal trên xe | Ảnh map/RViz, video tới goal, sai số dừng, tình huống chặn đường |
| 4 | Nhận diện vật mục tiêu khi đứng yên | Bộ ảnh có nhãn; precision/recall, unknown/nhận sai, latency trên Pi |
| 5 | Định vị vật trên map | Tọa độ dự đoán so với tọa độ đo thực; sai số XY và độ lặp lại |
| 6 | Tuần tra tích hợp | Tỉ lệ hoàn tất tuyến/tiếp cận, số báo trùng, mất mạng/USB và thời gian chạy |

Mức sai số chấp nhận và số lần lặp cần chốt trước với giảng viên, sau đó mới
dùng để kết luận đạt/chưa đạt. Chưa có cơ sở cam kết lịch hoàn thành từng mốc.

## 9. Minh chứng và tài liệu nên mang đi báo cáo

- [Kết quả triển khai Pi/ESP32/lidar](PI_SETUP.md).
- [Kiểm tra phần mềm, firmware, mock, Nav2](VALIDATION.md).
- [Kết quả camera và nhận diện](CAMERA_INSPECTION.md).
- [Hướng dẫn test map tạm](LIDAR_MAP_TEST.md).
- [Kích thước suy từ DXF](chassis_dimensions.png).
- Ảnh nhận diện mẫu trên laptop:
  `/home/binhh/ros2_ws/inspection_results/1792598525-499930043-annotated.jpg`.
- JSON nguyên bản:
  `/home/binhh/ros2_ws/inspection_results/1792598525-499930043.json`.
- Source tại `/home/binhh/ros2_ws/src/diff_drive_robot`; firmware binary và hash
  ở `firmware/esp32_micro_ros/artifacts/manifest.json`.

Map tạm trước đây không lưu nên chưa có file map/ảnh map làm minh chứng trong
bộ tài liệu này. Nếu cần hình cho slide, phải chạy lại phiên test và chụp RViz;
không dùng ảnh map tổng hợp làm minh chứng map môi trường thật.

## 10. Cách trình bày ngắn trước giảng viên

> Đến thời điểm hiện tại, em đã xây dựng nền tảng ROS 2 Jazzy cho robot vi sai
> và triển khai các package lên Raspberry Pi 4. ESP32 đã nạp firmware micro-ROS,
> giao tiếp serial với Pi và truyền trạng thái bánh ở 50 Hz. Lidar đã có dữ liệu
> thật khoảng 12 Hz và dựng được map tạm để kiểm tra đường dữ liệu. Camera OV5647
> đã chụp được ảnh 640×480; nhận diện chạy trực tiếp trên Pi mất khoảng 180 ms sau
> lần đầu, và chuỗi chụp–nhận diện–thông báo khoảng 2,5 giây. Kết quả được phát qua
> topic ROS và đã nhận trên laptop. Tuy nhiên, xe chưa chạy tự hành thực tế:
> động cơ, encoder và IMU còn phải đấu nối, hiệu chuẩn; Nav2 mới kiểm tra ở mức
> phần mềm. Bước tiếp theo là hoàn thiện odom thật, chạy điều hướng, rồi ghép
> camera–lidar để xác định tọa độ vật và tích hợp tuần tra tự động.

## 11. Những câu cần tránh khi báo cáo

- Không nói “đã tuần tra tự động” hoặc “Nav2 chạy xe thật thành công”.
- Không nói “đã có odom encoder chính xác” từ dữ liệu của ESP32 chưa nối encoder.
- Không nói “đã nhận diện đúng vật cản và tọa độ của nó” khi chưa ghép lidar–camera.
- Không dùng 3 ảnh thử hoặc confidence của mô hình làm độ chính xác toàn hệ thống.
- Không báo số liệu mock thành quãng đường hay khoảng phanh của xe thật.
- Không khẳng định map tạm đã được hiệu chuẩn hoặc dùng được cho điều hướng.

**Kết luận tiến độ:** đã kiểm chứng được các thành phần cảm biến/giao tiếp và
một pipeline nhận diện có publisher; đang ở giai đoạn tích hợp phần cứng chuyển
động và định vị, chưa nghiệm thu hệ thống tuần tra tự hành toàn phần.
