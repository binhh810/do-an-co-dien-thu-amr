# Chẩn đoán và sửa timeout encoder — 05/12/2026

## Nguyên nhân đã đo

Khi tạo/hủy các endpoint DDS, firmware cũ có thể mất một phản hồi ping trong cửa sổ 50 ms. `loop()` lập tức gọi `destroy_entities()`, dù các lệnh trước đó vẫn hợp lệ. Trong bài tái hiện với nguồn motor tắt, telemetry ghi `disconnect_reason=1` (ping); encoder mất khoảng 2,79 giây trong quá trình dựng lại phiên. Controller dừng đúng sau khoảng 0,314 giây, luồng nhận vẫn chạy, `rejected_age=0`, `rejected_data=0`. Pi không reboot hay báo sụt áp.

UDP giúp một số lượt thử nhưng vẫn tái hiện lỗi; không coi đổi DDS transport là bản sửa đầy đủ. Bản agent bỏ sao chép ROS graph cũng chỉ qua bài ngắn, không được chọn để triển khai. Bản sửa giữ agent micro-ROS gốc.

## Thay đổi

- Lệnh hợp lệ vừa nhận trong 250 ms chứng minh phiên còn sống; không thực hiện ping đồng bộ dư thừa lúc đó.
- Khi không có lệnh mới, ping vẫn chạy. Một lần thất bại xóa target và tuổi lệnh; chỉ ba lần thất bại liên tiếp mới dựng lại phiên. Watchdog motor vẫn tự dừng sau 250 ms; không kéo dài thời gian được phép chạy.
- Serial trả ngay phần byte đang có, không chờ lấp đầy buffer. ESP-IDF 4.4.7 `uart_read_bytes()` dùng lại thời gian chờ cho từng mục ringbuffer; đọc nhiều mục đến rải rác có thể vượt thời gian dự kiến. Buffer RX tăng từ 256 lên 2048 byte.
- Làm mới epoch thất bại không lập tức xóa mốc đồng bộ tốt gần nhất. Thử lại sau khoảng 500 ms; ba lần thất bại liên tiếp dựng lại phiên. Epoch tốt có giới hạn hiệu lực 30 giây; kiểm tra tuổi từng lệnh 250 ms và feedback 300 ms giữ nguyên. Thư viện XRCE xóa cờ `synchronized` khi bắt đầu refresh nhưng giữ `time_offset`; firmware quản lý riêng hiệu lực của mốc tốt gần nhất.
- `robot_env.sh` đặt profile UDP cho cả agent native; chỉ đặt biến `RMW_FASTRTPS_PUBLICATION_MODE` không cấu hình được agent dùng Fast DDS trực tiếp. `robot.launch.py` cũng đặt profile cho controller.
- Timeout phía hardware ghi số gói, số gói bị loại, tuổi header, thời gian từ gói cuối và lần chạy luồng nhận cuối.

Tham chiếu SDK: [ESP-IDF 4.4.7 uart_read_bytes](https://github.com/espressif/esp-idf/blob/v4.4.7/components/driver/uart.c), [Micro XRCE-DDS Client session](https://github.com/eProsima/Micro-XRCE-DDS-Client/blob/master/src/c/core/session/session.c). Mã SDK thực tế của bản build nằm trong `.pio/libdeps/esp32dev/micro_ros_platformio/build/mcu/src`.

## Telemetry

| Topic | Kiểu | Nội dung |
|---|---|---|
| `/esp32/transport_timing` | Vector3Stamped, 1 Hz | x/y/z = thời gian lớn nhất của đọc serial/ping/đồng bộ giờ, ms, tính từ boot và gồm cả khởi tạo |
| `/esp32/transport_state` | Vector3Stamped, 1 Hz | x = uptime giây; y = số lần dựng lại phiên vì lỗi; z = thời gian executor-spin lớn nhất, ms |
| `/esp32/status` | UInt32, 50 Hz | bit 12..14 = lý do dựng lại phiên gần nhất: 0 boot, 1 ping, 2 sync, 3 executor; các bit và PWM cũ giữ nguyên |

`tools/diagnose_encoder.py` chỉ đọc. Nó ghi khoảng cách nhận, tuổi header, độ trễ vòng lặp bộ ghi, PWM và tải CPU. Khi discovery làm chính bộ ghi bị kẹt, khoảng cách nhận có thể lớn dù controller vẫn nhận encoder: luôn đối chiếu `max_loop_gap`, log hardware và bộ đếm ESP32.

## Kiểm thử lặp lại

Các bài cố ý gây lỗi hoặc nạp firmware cần ngắt nguồn motor và giữ Pi bật. Bài quay bánh cần người xác nhận hai bánh kê chắc và nguồn motor sẵn sàng; script không tự suy đoán trạng thái vật lý.

### Kiểm thử không nối motor

```bash
g++ -std=c++17 tools/check_bounded_serial.cpp -o /tmp/check_bounded_serial
/tmp/check_bounded_serial
g++ -std=c++17 tools/check_transport_health.cpp -o /tmp/check_transport_health
/tmp/check_transport_health
```

`tools/feedback_integration/README.md` hướng dẫn bài ros2_control với fake peer ở domain **77**, tách khỏi robot domain 0. Bài này kiểm tra lệnh bình thường, chu kỳ bị trễ, mất encoder thật, timestamp cũ/tương lai, dữ liệu sai và tái cấu hình. Executable từ chối chạy ở domain khác.

### Ghi luồng và tải discovery trên Pi

```bash
source ~/ros2_ws/src/diff_drive_robot/deploy/robot_env.sh
python3 ~/ros2_ws/src/diff_drive_robot/tools/diagnose_encoder.py \
  --seconds 600 --output ~/robot_backups/encoder_trace.jsonl
# Terminal khác; chỉ tạo subscriber, không phát lệnh chạy:
python3 ~/ros2_ws/src/diff_drive_robot/tools/check_discovery_churn.py
python3 ~/ros2_ws/src/diff_drive_robot/tools/check_participant_churn.py
```

### Bài quay bánh

`tools/check_bench_wheels.py` chỉ phát xung tiến hoặc lùi 3,25 cm/s tối đa một giây, kiểm tra encoder/nguồn/các publisher trước khi chạy và gửi 0 khi kết thúc hoặc lỗi. Các cờ xác nhận vật lý bắt buộc. Tùy chọn `--fault-agent-pid` tạm dừng agent 0,8 giây sau 0,4 giây xung để kiểm tra watchdog thật; chỉ dùng với đúng PID native và người quan sát bánh đang kê. Có helper độc lập khôi phục agent ngay cả khi callback ROS của bài thử bị trễ.

## Bản nạp trong phiên sửa

Build floor với `ROBOT_FLOOR_TEST=1`, `ROBOT_FLOOR_MAX_WHEEL_RAD_S=1.0`, `ROBOT_BOUNDED_SERIAL_READ=1`, `ROBOT_SERIAL_RX_BUFFER_SIZE=2048`. Tốc độ điều khiển vẫn 3,25 cm/s. Không nạp bản 10 cm/s.

Binary và kết quả theo từng giai đoạn được lưu riêng trong `~/robot_backups/timeout_diagnosis_20261205` trên Pi và `~/ros2_ws/robot_backups/timeout_diagnosis_20261205` trên laptop. `firmware_manifest.json` chứa SHA-256 và đường dẫn rollback. Kết quả cuối của phiên được ghi trong `report.txt`; các log thử nghiệm UDP trước bản sửa có lỗi thật, không dùng làm kết quả đạt.

Diagnostic trial 2026-12-05: user requested increasing the feedback timeout. robot_nav.yaml sets feedback_timeout=0.6s; xacro reads this config with unchanged0.3s default for other configurations. ESP32 250ms command watchdog unchanged. This tolerates brief missing feedback and does not repair transport gaps. Compare fresh scan/odom, hardware deactivations and actual motion; do not mark root cause fixed after a passing trial.
