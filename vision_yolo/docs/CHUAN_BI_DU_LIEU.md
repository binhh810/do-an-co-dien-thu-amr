# Thu ảnh và gán nhãn công nghiệp

Hiện người dùng chưa có vật mẫu công nghiệp. Đã chuẩn bị công cụ để tập thao tác và thu dữ liệu khi có vật thật. Chưa thu dữ liệu thật hoặc huấn luyện mô hình công nghiệp.

## 1. Tập thao tác ngay bây giờ

Mở `Tap_gan_nhan.cmd`, hoặc cấu hình F5 số 5 trong VS Code. Cửa sổ có chữ **PRACTICE**, hiển thị một hình chữ nhật minh họa thùng carton.

1. Chọn lớp 1 — Thùng carton.
2. Kéo chuột từ góc trên trái đến góc dưới phải của vật minh họa, bao sát toàn bộ vật.
3. Nhấn **S** hoặc **Lưu nhãn + xác nhận**.
4. Nhấn **Kiểm tra dữ liệu** để xem ảnh đã duyệt và số vật theo lớp.

Ảnh và nhãn thực hành nằm riêng trong `datasets/practice`. Công cụ chuẩn bị dữ liệu thật chỉ đọc `datasets/raw` và `datasets/annotations` theo mặc định. Không chuyển hình minh họa sang bộ dữ liệu thật.

## 2. Bộ lớp đề xuất

`config/industrial_classes.json` chứa bộ nhãn đang đề xuất:

| ID YOLO | Phím | Nhãn | Vật thể |
|---|---|---|---|
| 0 | 1 | cardboard_box | Thùng carton |
| 1 | 2 | plastic_crate | Thùng/sọt nhựa công nghiệp |
| 2 | 3 | pallet | Pallet |
| 3 | 4 | drum | Thùng phuy |
| 4 | 5 | traffic_cone | Cọc tiêu |

Đây là ID của bộ lớp riêng, khác ID của mô hình COCO cũ. Chốt tên và thứ tự với nhóm trước khi thu/gán nhãn chính thức. Không tự đổi thứ tự sau khi đã gán nhãn. Công cụ phát hiện thay đổi ánh xạ lớp và yêu cầu kiểm tra lại nhãn.

`unknown` là trạng thái hệ thống khi chưa xác định được vật cản, không nằm trong bộ lớp huấn luyện này.

## 3. Thu ảnh khi có vật thật

Mở `Chup_va_gan_nhan.cmd` hoặc cấu hình F5 số 4.

1. Chọn tab **Thu ảnh thật**, bấm **Mở webcam**. Đóng các ứng dụng khác đang dùng camera.
2. Ghi mô tả cảnh, vật mẫu, nền và ánh sáng vào ô mô tả.
3. Đặt vật thật trong ảnh và nhấn **S** hoặc **Lưu ảnh**. Chương trình lưu ảnh gốc, không có khung dự đoán hoặc nhãn tự động.
4. Đổi góc nhìn/khoảng cách trước ảnh tiếp theo. Không chụp liên tục nhiều ảnh gần giống hệt nhau.
5. Khi thực sự chuyển sang cảnh, nền hoặc buổi thu khác, bấm **Bắt đầu phiên / cảnh mới**, ghi lại mô tả rồi chụp tiếp.
6. Bấm **Dừng webcam** khi hoàn tất.

Ảnh được lưu ở `datasets/raw/session_THOI_GIAN/`. Mô tả được ghi vào `session.json` lúc lưu ảnh đầu tiên của phiên. Nếu đổi mô tả/cảnh sau đó, bắt đầu phiên mới.

Thư mục phiên được dùng làm nhóm chia tập. Không chia cùng cảnh thành nhiều phiên giả để lách việc tách train/test. Bộ dữ liệu cần nhiều cảnh thực tế; tách theo phiên không tự chứng minh đã hết rò rỉ nếu các phiên vẫn gần giống nhau.

## 4. Gán nhãn thật

1. Chuyển sang tab **Gán nhãn**, bấm **Nạp lại danh sách ảnh**.
2. Chọn đúng lớp rồi kéo khung bao quanh một vật. Lặp lại cho mọi vật thuộc các lớp mục tiêu trong ảnh, kể cả khi ảnh chứa nhiều loại.
3. Khung nằm sát phần vật nhìn thấy; không bao gộp pallet với toàn bộ chồng thùng phía trên.
4. Dùng **U** để bỏ khung cuối nếu thao tác sai. Kiểm tra ảnh rồi bấm **S** để lưu và xác nhận.
5. Nếu chắc chắn không có lớp mục tiêu nào trong ảnh, chọn **Ảnh nền** rồi lưu. Ảnh có mục tiêu chưa gán nhãn không được đánh dấu là nền.
6. Dùng **N/P** hoặc nút tương ứng để chuyển ảnh. Lưu thay đổi trước khi chuyển.

Nhãn YOLO chuẩn hóa theo kích thước ảnh được lưu trong `datasets/annotations/session/`. File `.review.json` ghi lại hash ảnh, nhãn và ánh xạ lớp tại lúc duyệt. Ảnh chưa duyệt không được tự động coi là ảnh nền. Nếu chỉnh file nhãn bên ngoài hoặc thay ảnh, kiểm tra và lưu lại trong công cụ.

## 5. Kiểm tra và chia tập

Xem thống kê bằng cấu hình F5 số 6 hoặc:

```powershell
.\.venv\Scripts\python.exe dataset_pipeline.py status
```

Khi đủ ảnh đã duyệt ở nhiều cảnh, chạy task **AMR: Chuan bi train val test** hoặc:

```powershell
.\.venv\Scripts\python.exe dataset_pipeline.py prepare
```

Công cụ yêu cầu ít nhất 3 phiên cảnh độc lập và có thể chia sao cho mỗi lớp xuất hiện ở cả train, val, test. Với chỉ 3 phiên, cần có đủ các lớp trong mỗi phiên. Khi có nhiều phiên hơn, nên thu đa dạng cả cảnh một vật và nhiều vật. Đích chia khoảng 70/15/15 theo số phiên; với tập nhỏ tỉ lệ thực tế sẽ khác.

Ảnh chưa duyệt được bỏ qua có thống kê; dữ liệu đã duyệt bị lỗi sẽ chặn xuất. Công cụ kiểm tra nhãn, ảnh, hash và ảnh trùng nội dung. Tập mới được sao chép sang `datasets/prepared/THOI_GIAN/`, chứa `data.yaml` và `manifest.json`; không ghi đè bản xuất trước.

Đủ điều kiện xuất chỉ có nghĩa định dạng và cách chia hợp lệ, không có nghĩa số lượng/độ đa dạng đã đủ để train tốt. Phải xem lại chất lượng nhãn, số ảnh từng lớp, độ đa dạng và sự độc lập giữa cảnh.

## 6. Kiểm tra trước khi huấn luyện

Thay `TEN_BO_DU_LIEU` bằng tên thư mục vừa xuất:

```powershell
.\.venv\Scripts\python.exe train_industrial.py --dataset datasets/prepared/TEN_BO_DU_LIEU
```

Lệnh trên chỉ kiểm tra dữ liệu và in cấu hình. Khi sẵn sàng mới thêm `--run`:

```powershell
.\.venv\Scripts\python.exe train_industrial.py --dataset datasets/prepared/TEN_BO_DU_LIEU --epochs 50 --run
```

Máy hiện dùng PyTorch CPU. Chưa bắt đầu huấn luyện vì chưa có ảnh công nghiệp thật. Kết quả train sau này nằm trong `runs/industrial_THOI_GIAN/`; cần đánh giá model trên tập test và camera CSI trước khi kết luận đáp ứng đề tài. File config nhận diện cũ vẫn dùng model COCO đến khi chủ động đổi đường dẫn sang model riêng đã huấn luyện.

Nguồn định dạng: [Ultralytics YOLO detection dataset](https://docs.ultralytics.com/datasets/detect/). Nguồn train API: [Ultralytics Train](https://docs.ultralytics.com/modes/train/).
