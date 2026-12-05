# AMR Vision — Thị giác máy và tích hợp

Thư mục làm việc riêng của thành viên 3: nhận diện bằng camera, ghép dữ liệu Lidar, tọa độ và báo cáo. Phần webcam chạy trên Windows; package ROS 2 thử nghiệm đã có mã nguồn nhưng chưa build/chạy thực tế; phần ghép Lidar/TF chưa triển khai. Kiến trúc đích của nhóm là Raspberry Pi 4 + laptop chạy ROS 2 Jazzy.

## Lõi process_frame và mục tiêu 15 FPS

Đã tách API `process_frame(frame)` nhận BGR `uint8`, mặc định 640×480, khỏi nguồn webcam. Ngưỡng, ROI và kích thước nằm trong `config/default.json`. Timestamp và `dt_s` lấy từ thời gian thực giữa các frame. Xem [hướng dẫn đầy đủ](docs/PROCESS_FRAME.md) để dùng API, đo hiệu năng và thay nguồn CSI sau này.

Định hướng: môi trường công nghiệp, giả định kho/nhà xưởng. Bộ lớp đề xuất và công việc chuẩn bị nằm trong `docs/VAT_CAN_CONG_NGHIEP.md`. Mô hình hiện tại chưa được huấn luyện cho bộ lớp công nghiệp này.

## Khi chưa có vật mẫu công nghiệp

Nhấp đúp **`Tap_gan_nhan.cmd`**, hoặc chọn cấu hình F5 **5 - TAP GAN NHAN**. Công cụ mở ảnh minh họa riêng để bạn tập chọn lớp, kéo khung bao và lưu nhãn. Đây là hình thực hành, không phải ảnh huấn luyện thật.

Khi có vật mẫu, dùng **`Chup_va_gan_nhan.cmd`** hoặc cấu hình F5 **4 - Thu anh that va gan nhan cong nghiep**. Làm theo [hướng dẫn chuẩn bị dữ liệu](docs/CHUAN_BI_DU_LIEU.md).

## Bắt đầu trong Visual Studio Code

1. Mở thư mục `AMR_Vision_Project` hoặc file `AMR_Vision.code-workspace` bằng VS Code.
2. Mở `main.py`.
3. Mở **Run and Debug** bằng **Ctrl+Shift+D**, chọn **1 - Webcam: nhan dien va luu bao cao** rồi nhấn **F5**.
4. Trong cửa sổ webcam, nhấn **S** để lưu ảnh/báo cáo; **Q** hoặc **Esc** để thoát.
5. Kết quả lưu trong `outputs`. Mở `docs/KE_HOACH.md` để theo dõi công việc tiếp theo.

Debugger đã chỉ định Python trong `.venv` của dự án. Nếu VS Code yêu cầu chọn interpreter, chọn `.venv/Scripts/python.exe`. Dùng cấu hình F5 ở trên; nút **Run Code** của extension Code Runner có thể dùng Python khác.

Có thể chạy ngoài VS Code bằng cách nhấp đúp `Chay_webcam.cmd`.

## Cấu trúc

```text
AMR_Vision_Project/
├── main.py                       Điểm khởi động
├── dataset_tool.py               Thu ảnh thật và gán nhãn thủ công
├── dataset_pipeline.py           Kiểm tra dữ liệu, chia theo phiên chụp
├── train_industrial.py            Kiểm tra trước khi train; --run mới huấn luyện
├── process_frame.py              API dùng từ nguồn ảnh bất kỳ
├── benchmark_processing.py       Đo thời gian xử lý, không mở camera
├── src/frame_processor.py        Lõi BGR → ROI → YOLO → kết quả
├── src/camera_source.py          Nguồn webcam, bộ đệm ảnh mới nhất
├── src/webcam_detect.py          Vòng lặp hiển thị, pacing và lưu báo cáo
├── src/reporting.py              Lưu bằng chứng và thống kê thời gian
├── src/vision_config.py          Kiểm tra cấu hình
├── config/default.json           Camera, model, confidence, kích thước suy luận
├── models/yolo11n.pt             Mô hình có sẵn
├── datasets/                     Ảnh thô, nhãn và chia tập dữ liệu
├── outputs/                      Ảnh và báo cáo khi nhấn S
├── logs/                         Kết quả kiểm tra
├── docs/                         Kế hoạch, phiếu thử, giao tiếp với thành viên 2
├── ros2/                         Package ROS thử nghiệm, chưa build/chạy thực tế
├── .vscode/                      Cấu hình interpreter, F5 và task
├── requirements-lock.txt         Phiên bản thư viện của môi trường đã cài
└── .venv/                        Môi trường Python riêng, không đưa lên Git
```

## Chỉnh thông số

Sửa `config/default.json`, lưu file rồi dừng/chạy lại chương trình:

| Trường | Ý nghĩa |
|---|---|
| `source` | Chỉ số camera, mặc định `0`; thử `1` nếu cần |
| `width`, `height` | Chuẩn ảnh cho lõi, mặc định 640×480; adapter kiểm tra/chuẩn hóa ảnh nguồn |
| `model` | Đường dẫn trọng số, tính từ thư mục dự án |
| `conf` | Ngưỡng confidence từ lớn hơn 0 đến 1, mặc định 0.5 |
| `imgsz` | Kích thước suy luận, mặc định 416; có thể thử 640 để so sánh |
| `target_fps` | Mục tiêu 15 FPS, không phải FPS đo được |
| `roi` | Vùng x/y/width/height theo pixel ảnh gốc; null là toàn ảnh |
| `iou`, `min_box_area_px` | Ngưỡng NMS và diện tích bbox tối thiểu |

Tham số dòng lệnh ghi đè giá trị JSON. Ví dụ trong terminal của VS Code:

```powershell
.\.venv\Scripts\python.exe .\main.py --source 0 --conf 0.5 --imgsz 416
```

## Các chế độ đã chuẩn bị

- **F5, cấu hình 1:** nhận diện trực tiếp, lưu bằng S.
- **F5, cấu hình 2:** chỉ kiểm tra đọc 5 khung hình camera.
- **F5, cấu hình 3:** nhận diện 12 khung hình, lưu thống kê vào `logs/inference_check.json`.
- **Ctrl+Shift+B:** chạy task webcam.
- **F5, cấu hình 4:** mở công cụ thu ảnh thật và gán nhãn công nghiệp.
- **F5, cấu hình 5:** tập gán nhãn trên hình minh họa riêng, không dùng để train.
- **F5, cấu hình 6:** thống kê dữ liệu thật, số ảnh đã duyệt và lỗi nhãn.
- **F5, cấu hình 7:** benchmark lõi trên ảnh đã lưu, không dùng webcam.
- **F5, cấu hình 8:** đo pipeline webcam thật qua 90 frame.

Chỉ mở một chương trình dùng webcam tại một thời điểm. Đóng cửa sổ thử cũ trước khi chạy bản này.

## Kết quả và giới hạn hiện tại

Nhấn S sẽ lưu ảnh gốc, ảnh có khung bao, JSON theo lần quan sát và nối các detection vào `outputs/detections.csv`. Ảnh chỉ được lưu khi nhấn S, không tự quay video. Xử lý nhận diện tại máy.

Bounding box dùng pixel. `position_valid=false` vì chưa có Lidar/TF. Nhãn dùng tiếng Anh của mô hình huấn luyện sẵn; chưa phải danh sách lớp đã chốt cho đề tài. Không có detection không chứng minh khu vực không có vật cản. Chưa suy ra vật tĩnh/động hoặc định danh lại vật qua nhiều lần quan sát.

Confidence là điểm của mô hình, không phải độ chính xác đã kiểm định. Bộ dữ liệu và kiểm thử là việc cần làm tiếp trước khi kết luận mô hình đáp ứng đề tài.

## Tài liệu trong dự án

- [Thứ tự công việc](docs/KE_HOACH.md)
- [API process_frame, cấu hình, benchmark và nguồn CSI](docs/PROCESS_FRAME.md)
- [Vật cản công nghiệp đề xuất](docs/VAT_CAN_CONG_NGHIEP.md)
- [Thu ảnh, gán nhãn và chuẩn bị huấn luyện](docs/CHUAN_BI_DU_LIEU.md)
- [Phiếu kiểm thử đầu tiên](docs/PHIEU_KIEM_THU.md)
- [Dữ liệu và nhãn](datasets/README.md)
- [Giao tiếp dự kiến với thành viên 2](docs/GIAO_TIEP_ROS2.md)
- [Giai đoạn ROS 2](ros2/README.md)

## Khôi phục môi trường trên Windows

Môi trường hiện tại dùng Python 3.14.3. Khi chuyển máy, chọn Python và thư viện phù hợp với máy đích; bản khóa này ghi lại môi trường Windows đã thử, không dùng nguyên trạng để cài ROS 2/Linux.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install torch==2.14.1+cpu torchvision==0.29.1+cpu --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
```

Trọng số lấy từ kho chính thức Ultralytics:
`https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt`

SHA256: `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`.

VS Code: [cấu hình Python debugger](https://code.visualstudio.com/docs/python/debugging), [môi trường Python](https://code.visualstudio.com/docs/python/environments).
