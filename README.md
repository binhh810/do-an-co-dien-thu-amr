# Nghiên cứu hệ thống nhận diện và phân loại vật cản tĩnh chủ động cho Robot tự hành trên ROS 2

Kho lưu trữ tổng hợp các hạng mục đóng góp chính trong đồ án chuyên ngành Cơ điện tử (**Lớp `EMA3148_1` – Nhóm 7**, Trường Đại học Công nghệ – ĐHQGHN).

## Cấu trúc thư mục

```text
EMA3148_1_N17_GitHub/
├── vision_yolo/              # Toàn bộ pipeline thị giác máy tính, quản lý dữ liệu & huấn luyện YOLO26n
│   ├── src/                  # Lõi tách lớp FrameProcessor, CameraSource, VisionConfig, Reporting
│   ├── config/               # Cấu hình vận hành chuẩn (default.json: 640x480 BGR, 15 FPS)
│   ├── ros2/amr_vision/      # Gói ROS 2 (DetectorNode + bộ bỏ phiếu đa khung hình voting.py)
│   ├── models/best2.pt       # Trọng số YOLO26n tinh chỉnh 5 lớp thực tế (mAP@0.5 = 99,11%)
│   ├── tests/                # Bộ kiểm thử đơn vị tự động (FrameProcessor, DatasetPipeline, Voting)
│   ├── logs/ & outputs/      # Kết quả benchmark CPU (P95 = 25,2–26,5 ms) và suy luận ngoài tập test2
│   ├── docs/                 # Tài liệu thiết kế pipeline, giao tiếp ROS 2 và chuẩn bị dữ liệu
│   ├── train_yolo26n.py      # Kịch bản huấn luyện YOLO26n
│   ├── dataset_tool.py       # Công cụ thu ảnh & gán nhãn
│   └── dataset_pipeline.py   # Kiểm định SHA-256 & chia tập chống rò rỉ dữ liệu theo phiên
├── firmware_esp32/           # Firmware điều khiển tầng thấp ESP32-WROOM-32 (PlatformIO + micro-ROS)
│   ├── platformio.ini        # Cấu hình build esp32_navigation
│   ├── include/              # robot_config.h (GPIO, PID, Encoder), bounded_serial_read.h, transport_health.h
│   └── src/main.cpp          # Vòng PID 2 bánh, đọc Encoder x4, IMU MPU6050, Watchdog 250 ms
└── report/                   # Báo cáo BTL hoàn chỉnh và bộ sơ đồ khối / lưu đồ thuật toán
    ├── EMA3148_1_N17.docx    # Báo cáo nộp chính thức (31 trang, chuẩn Mục lục & Tài liệu tham khảo)
    └── diagrams/             # Sơ đồ khối phần cứng và 3 lưu đồ thuật toán cốt lõi (PNG + Draw.io)
```

## Hướng dẫn nhanh

- **Chạy kiểm thử khối thị giác (`vision_yolo`):**
  ```bash
  cd vision_yolo
  pip install -r requirements-lock.txt
  pytest
  ```
- **Biên dịch firmware ESP32 (`firmware_esp32`):**
  ```bash
  cd firmware_esp32
  pio run -e esp32_navigation
  ```
