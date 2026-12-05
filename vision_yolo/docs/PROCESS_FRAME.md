# Lõi xử lý ảnh BGR và nguồn camera riêng

## 1. Yêu cầu và phần đã triển khai

| Yêu cầu | Cách thực hiện |
|---|---|
| Python + OpenCV | Kiểm tra ảnh, cắt ROI, lọc và vẽ bounding box bằng NumPy/OpenCV; giữ YOLO11n làm bộ nhận diện hiện có |
| Ảnh BGR, uint8, 640×480 | Mặc định `frame.shape == (480, 640, 3)` và `frame.dtype == np.uint8`; sai chuẩn thì báo lỗi |
| Hàm `process_frame(frame)` | API ở `process_frame.py`, xử lý ở `src/frame_processor.py` |
| Tách đọc webcam | `src/camera_source.py`; lõi không mở camera, cửa sổ hoặc ghi báo cáo |
| Tham số trong cấu hình | `config/default.json`; kiểm tra tính hợp lệ ở `src/vision_config.py` |
| Mục tiêu 15 FPS | Ngân sách xử lý 1000/15 = 66,67 ms; có benchmark và đo FPS thực |
| Thời gian thực giữa frame | Timestamp monotonic, `dt_s` đo từ hai frame thực; không thay bằng `1/15` |
| Thay nguồn CSI sau này | Adapter CSI chuyển ảnh thành BGR uint8 và cấp cho cùng API |

Mô hình hiện tại vẫn là YOLO11n COCO. Việc tách hàm không tạo ra khả năng nhận 5 lớp công nghiệp khi chưa có dữ liệu và model đã train. Chưa thực hiện ghép Lidar/TF hoặc xác nhận tĩnh/động.

## 2. Cấu trúc và luồng dữ liệu

```text
WebcamSource [thread, bộ đệm 1 ảnh mới nhất]
    ↓ CameraFrame(frame BGR, timestamp_s, sequence)
FrameProcessor.process_frame(frame, timestamp_s=...)
    ↓ FrameResult
Webcam runner → hiển thị / nhấn S lưu ảnh và báo cáo / giới hạn tốc độ
```

| File | Trách nhiệm |
|---|---|
| `process_frame.py` | API import gọn cho chương trình khác |
| `src/frame_processor.py` | Nạp model một lần, warmup, kiểm tra frame, ROI, detection, thời gian xử lý |
| `src/camera_source.py` | Mở/đọc/dừng webcam; chuẩn hóa ảnh và đóng camera khi lỗi |
| `src/webcam_detect.py` | Vòng lặp ứng dụng, giới hạn tốc độ, phím S/Q, thống kê phiên chạy |
| `src/reporting.py` | Lưu ảnh, JSON/CSV và thống kê mean/p50/p95 |
| `src/vision_config.py` | Đọc JSON và kiểm tra các giá trị |
| `benchmark_processing.py` | Đo lõi trên ảnh có sẵn, không cần mở camera |
| `tests/test_frame_processor.py` | Kiểm thử chuẩn ảnh, ROI, BGR, thời gian không đều, nguồn ảnh và ngân sách FPS |

Không nạp model lại mỗi frame. Gọi `configure_processor()` hoặc tạo `FrameProcessor` và warmup một lần khi chương trình khởi động. Model khởi tạo có thể tốn vài giây và được đo riêng khỏi thời gian xử lý ổn định.

## 3. Dùng đúng hàm process_frame(frame)

Chạy ví dụ dưới đây từ thư mục gốc dự án:

```python
from pathlib import Path
import cv2
import numpy as np
from process_frame import configure_processor, process_frame

configure_processor("config/default.json")  # thực hiện một lần

# Ảnh ví dụ đã lưu từ webcam, đường dẫn lấy từ outputs.
path = next(Path("outputs").glob("*_raw.jpg"))
frame = cv2.imdecode(np.frombuffer(path.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
if frame is None:
    raise RuntimeError("Không đọc được ảnh")

result = process_frame(frame)
print(result.detections)
print(result.metadata())
cv2.imshow("Ket qua", result.annotated_frame)
cv2.waitKey(0)
cv2.destroyAllWindows()
```

`cv2.IMREAD_COLOR` ở ví dụ tạo ảnh BGR. Lõi không tự suy đoán xem một mảng 3 kênh đang là RGB hay BGR; nguồn ảnh phải bảo đảm thứ tự kênh.

Với nhiều luồng camera, tạo một `FrameProcessor` riêng cho mỗi luồng. Mỗi instance nhận frame tuần tự. API hàm toàn cục phù hợp một luồng; không gọi đồng thời trên nhiều thread.

## 4. Đầu vào và đầu ra

Đầu vào mặc định: `numpy.ndarray`, `(480, 640, 3)`, `uint8`, giá trị kênh 0–255, thứ tự BGR. Kích thước khác chỉ được chấp nhận nếu chủ động thay `width`, `height` và ROI trong cấu hình. Lõi không tự resize hoặc chuyển RGB.

Nguồn webcam có thể resize khi camera không cấp đúng kích thước và `resize_source=true`. Kích thước gốc được ghi trong thống kê. Đặt `resize_source=false` nếu muốn báo lỗi ngay. Khi ghép Lidar/camera, nội tại camera phải tương ứng ảnh sau resize/crop; không dùng CameraInfo cũ mà chưa điều chỉnh/hiệu chuẩn đúng.

Lõi không sửa mảng đầu vào. `FrameResult.annotated_frame` là ảnh BGR mới, cùng kích thước và dtype với đầu vào.

Ví dụ một detection:

```json
{
  "class_id": 67,
  "label": "cell phone",
  "confidence": 0.8,
  "bbox_xyxy_pixels": [120.0, 80.0, 310.0, 400.0]
}
```

Đây chỉ là ví dụ schema với nhãn COCO, không phải kết quả nhận diện công nghiệp. Khung bao trả theo **ảnh đầy đủ** ngay cả khi model chạy trên ROI. Tọa độ theo pixel, cạnh phải/dưới có thể bằng width/height. Danh sách rỗng nghĩa là chưa phát hiện được đối tượng, không chứng minh vùng ảnh trống.

| Trường kết quả | Ý nghĩa |
|---|---|
| `detections` | Danh sách nhãn, confidence, bbox |
| `annotated_frame` | Ảnh kết quả để hiển thị, không tự lưu |
| `timestamp_s` | Timestamp monotonic của ảnh/callback |
| `dt_s` | Khoảng thời gian từ frame được xử lý trước; frame đầu trả `None` |
| `observed_fps` | (N−1)/(timestamp cuối−đầu), cửa sổ tối đa `fps_window` frame |
| `processing_ms` | Tiền xử lý + inference + hậu xử lý + vẽ ảnh, không gồm capture/GUI/lưu ảnh/pacing |
| `within_budget` | Frame có xử lý trong ngân sách 66,67 ms mặc định hay không |
| `metadata()` | Dữ liệu có thể ghi JSON; `position_valid=false`, `motion_status=not_estimated` |

## 5. Chỉnh cấu hình

Sửa `config/default.json`, lưu file rồi khởi động lại chương trình. Ví dụ ROI giới hạn vùng trung tâm:

```json
"roi": {"x": 80, "y": 80, "width": 480, "height": 360}
```

`x,y` là góc trên trái. `x+width <= 640`, `y+height <= 480`. Bản mặc định dùng toàn ảnh để chưa loại mất vật ở mép/gần sàn.

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| `width`, `height` | 640, 480 | Kích thước giao diện ảnh đầu vào |
| `target_fps` | 15 | Mục tiêu và giới hạn vòng lặp; không phải FPS đo được |
| `source` | 0 | Camera index |
| `model` | models/yolo11n.pt | Trọng số đã có trong dự án |
| `imgsz` | 416 | Kích thước inference nội bộ của YOLO, khác kích thước giao diện 640×480 |
| `conf` | 0.5 | Ngưỡng confidence; cần đánh giá thực nghiệm |
| `iou` | 0.45 | Ngưỡng NMS của YOLO |
| `max_detections` | 100 | Giới hạn số detection |
| `min_box_area_px` | 25 | Bỏ khung quá nhỏ theo pixel² trong ảnh ROI ở kích thước gốc |
| `cpu_threads` | 4 | Số thread cho PyTorch/OpenCV; benchmark lại khi đổi máy |
| `fps_window` | 60 | Cửa sổ tính FPS thực |
| `warmup_frames` | 3 | Số inference khởi động, không tính là ảnh quan sát |
| `draw_roi`, `draw_labels` | true | Hiển thị ROI/nhãn |
| `resize_source` | true | Cho adapter webcam resize về kích thước giao diện |
| `camera_timeout_s` | 3 | Thời gian chờ ảnh mới/dừng thread |

`imgsz=416` không có nghĩa ảnh đầu vào phải 416×416. YOLO xử lý resize/letterbox bên trong và trả box theo kích thước crop đầu vào; lõi cộng offset ROI để đưa về ảnh đầy đủ. Không nhân thêm hệ số 640/416 lên kết quả.

Các tham số không hợp lệ bị từ chối trước khi mở webcam. Nếu thay kích thước ảnh, sửa ROI tương ứng hoặc đặt `roi=null` để dùng toàn ảnh.

## 6. Thời gian và chuyển động

Ở webcam, timestamp được lấy bằng `time.monotonic()` ngay sau khi đọc frame. Đây là thời điểm phần mềm nhận ảnh, chưa phải timestamp phơi sáng phần cứng. Khi gọi `process_frame(frame)` mà không cấp timestamp, lõi đo thời điểm lời gọi thực tế.

Nếu nguồn CSI cấp timestamp tin cậy, gọi:

```python
result = processor.process_frame(frame_bgr, timestamp_s=capture_timestamp_seconds)
```

Toàn bộ frame của một instance phải dùng cùng đồng hồ và đơn vị giây, timestamp tăng dần. Không trộn monotonic với Unix time, ROS time hoặc SensorTimestamp chưa đổi đơn vị. Khi đổi luồng/seek video hoặc đồng hồ bị reset, gọi `processor.reset_timing()`.

Nếu phát triển tracking sau này:

```python
dt = timestamp_now - timestamp_previous
velocity_px_s = (center_now - center_previous) / dt
```

Chỉ tính khi đã ghép đúng cùng đối tượng và `dt>0`. Không dùng `(center_now-center_previous)*15`. Frame đầu, mất track hoặc không có timestamp hợp lệ thì chưa trả vận tốc. Vận tốc ảnh là pixel/s, không phải m/s. Robot/camera chuyển động làm vật đứng yên thay đổi vị trí ảnh; cần Lidar/TF và bù chuyển động robot trước khi xác nhận vật tĩnh trên bản đồ.

Hiện lõi **không tính vận tốc vật thể hoặc khẳng định vật tĩnh**. Các trường thời gian và test giãn cách frame không đều đã chuẩn bị cho bước đó.

## 7. Chạy trong VS Code

1. Mở `AMR_Vision.code-workspace` và chọn đúng `.venv` của dự án.
2. F5 cấu hình **1 - Webcam**: chạy trực tiếp. Nhấn S lưu bằng chứng, Q/Esc thoát.
3. F5 cấu hình **7 - Benchmark process_frame**: chạy trên ảnh đã lưu, không dùng camera.
4. F5 cấu hình **8 - Webcam 15 FPS: do 90 frame**: đo luồng thật và ghi `logs/webcam_15fps_check.json`.

Chạy từ PowerShell:

```powershell
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe benchmark_processing.py --frames 120
.\.venv\Scripts\python.exe main.py --headless --max-frames 90 --summary logs/webcam_15fps_check.json
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Camera source liên tục đọc vào một ô đệm; vòng xử lý lấy ảnh mới nhất. Ảnh camera bị bỏ qua có chủ đích khi camera nhanh hơn xử lý, được đếm trong `skipped_capture_frames`. Không suy luận lại cùng sequence để tạo FPS giả. `sleep` chỉ bù thời gian còn lại của chu kỳ chạy; phép tính dt luôn lấy timestamp thật, bao gồm cả khi trễ hoặc bỏ frame.

## 8. Kết quả đo trên laptop hiện tại

Đã đo ngày 02/12/2026, Python 3.14.3, OpenCV 5.0.0, CPU 4 thread, YOLO11n, inference 416, ROI toàn ảnh:

| Phép đo | Kết quả |
|---|---|
| 120 frame phát lại từ ảnh thật đã lưu | Mean 21,00 ms; p95 26,50 ms; 0/120 frame vượt 66,67 ms |
| Webcam thật 90 frame | Mean xử lý 18,03 ms; p95 25,23 ms; FPS ảnh được xử lý theo timestamp khoảng 10,94 |
| Webcam riêng, không YOLO, 60 frame | Khoảng 10,11 FPS trong điều kiện thử |

Kết luận: **lõi đủ ngân sách xử lý 15 FPS trong các phép đo này; luồng webcam hiện chưa đạt 15 FPS đầu cuối**. Việc camera riêng chỉ khoảng 10 FPS cho thấy nguồn ảnh/điều kiện capture đang giới hạn luồng trong lần thử, không phải thời gian inference. Chưa xác định riêng nguyên nhân phần cứng, driver hay phơi sáng. Có thể kiểm tra ánh sáng/cấu hình FPS của camera hoặc nguồn khác khi cần.

Ảnh benchmark lưu hiện chỉ có một cảnh lặp lại; không phải đánh giá độ chính xác hay tải của mọi cảnh. Tốc độ trên Raspberry Pi 4, camera CSI và model công nghiệp phải đo lại. Khởi tạo/warmup đo riêng khoảng 6,8 giây trong lần benchmark này. Không đảm bảo 15 FPS trên Pi chỉ từ kết quả laptop.

Số liệu gốc: `logs/processing_benchmark.json`, `logs/webcam_15fps_check.json`, `logs/camera_capacity_check.json`. Trường `target_fps=120` trong phép đo camera riêng chỉ là trần vòng lặp để đo khả năng nguồn, không phải camera đạt 120 FPS.

## 9. Thay nguồn bằng CSI/ROS 2 Jazzy

Giữ nguyên lõi. Adapter mới cần:

1. Nhận ảnh từ camera CSI/libcamera hoặc topic ROS 2 trên Pi.
2. Chuyển đúng định dạng native sang BGR uint8; không mặc định mọi format tên RGB đều có layout giống OpenCV.
3. Cấp ảnh đúng 640×480 và timestamp nhất quán; bảo đảm calibration/CameraInfo tương ứng.
4. Gọi API rồi chuyển detection và metadata sang giao diện ROS đã thống nhất.

Ở ROS callback có thể dùng `cv_bridge` với `desired_encoding='bgr8'`, sau đó kiểm tra kích thước. Lấy monotonic ngay đầu callback để cấp `timestamp_s` cho API hiện tại; giữ `header.stamp` riêng để ghép Lidar/TF đúng thời điểm cảm biến. API hiện ghi clock monotonic, không truyền trực tiếp Unix time hoặc ROS time vào đó. Nếu sau này dùng timestamp cảm biến từ một miền clock khác cho tracking, phải thiết kế thêm ánh xạ clock và metadata tương ứng. Không dùng timestamp benchmark hoặc thay `header.stamp` bằng thời gian kết thúc inference.

Package ROS cũ trong `ros2/amr_vision` hiện còn đường suy luận riêng; chưa tự động chuyển package đó sang dùng lõi này hoặc xác nhận tương thích Jazzy trong nhiệm vụ này. Việc đó cần xử lý packaging Python và build/test trên môi trường ROS thật. Hiện bạn có thể kiểm tra lõi và webcam trên Windows độc lập.

## Tài liệu tham chiếu

- [Ultralytics Predict](https://docs.ultralytics.com/modes/predict/): ảnh NumPy, tham số inference và bbox.
- [Python monotonic](https://docs.python.org/3/library/time.html#time.monotonic): đồng hồ không bị thay đổi bởi chỉnh giờ hệ thống.
- [OpenCV VideoCapture](https://docs.opencv.org/4.x/d8/dfe/classcv_1_1VideoCapture.html): đọc và giải phóng nguồn ảnh.
