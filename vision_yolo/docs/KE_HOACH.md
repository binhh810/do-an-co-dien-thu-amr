# Kế hoạch phần thị giác máy và tích hợp

## Đã chuẩn bị

- [x] Tách `process_frame(frame)` với chuẩn BGR uint8, cấu hình ROI/ngưỡng và timestamp thực.
- [x] Tách nguồn webcam, dùng ảnh mới nhất và thống kê riêng thời gian xử lý/FPS ảnh thực.
- [x] Benchmark lõi đạt ngân sách 66,67 ms trên laptop trong phép đo hiện tại; webcam thực khoảng 11 FPS, chưa đạt 15 FPS đầu cuối. Xem `PROCESS_FRAME.md`.

- [x] Tạo dự án VS Code và cấu hình chạy/debug.
- [x] Chuyển chương trình nhận diện webcam vào `src`.
- [x] Chuẩn bị cấu hình JSON, model và chức năng lưu ảnh/báo cáo.
- [x] Cài môi trường Python riêng và kiểm tra các thư viện không xung đột.
- [x] Chạy kiểm tra 12 khung hình bằng môi trường mới.
- [x] Chạy F5 trong VS Code, nhận diện điện thoại và thử phím S lưu ảnh/JSON/CSV.
- [x] Chuẩn bị công cụ thu ảnh, gán nhãn thủ công và chế độ thực hành riêng.
- [x] Chuẩn bị kiểm tra nhãn đã duyệt, chia tập theo phiên và kiểm tra trước khi train.
- [x] Kiểm thử kéo khung/lưu nhãn trên giao diện thực hành, mở/dừng webcam, và 7 kiểm tra tự động về tính hợp lệ dữ liệu.

Hiện chưa có vật mẫu công nghiệp. Bắt đầu bằng chế độ thực hành trong `CHUAN_BI_DU_LIEU.md`; chưa thu ảnh thật hoặc huấn luyện công nghiệp.

## Việc cần làm theo thứ tự

1. [ ] Chốt bộ lớp công nghiệp với cả nhóm: thùng carton, thùng nhựa, pallet, thùng phuy, cọc tiêu. Kiểm tra khả năng quan sát của Lidar; xem `VAT_CAN_CONG_NGHIEP.md`.
2. [ ] Thử mỗi lớp ở nhiều khoảng cách, góc nhìn và ánh sáng; điền `PHIEU_KIEM_THU.md`.
3. [ ] Đánh giá lỗi nhận nhầm, bỏ sót và thời gian xử lý; kiểm tra lớp cần dùng có trong mô hình không.
4. [ ] Thu ảnh thật các lớp công nghiệp đã chốt, gán nhãn và tách train/validation/test theo cảnh/buổi quay.
5. [ ] Huấn luyện bổ sung các lớp công nghiệp và đánh giá trên tập test độc lập.
6. [ ] Bổ sung xác nhận nhãn qua nhiều khung hình, timeout và trạng thái không đủ bằng chứng. *(15/11: đã viết và kiểm thử logic trong `ros2/amr_vision/amr_vision/voting.py`; chưa thử với ảnh thật.)*
7. [ ] Chốt giao tiếp với thành viên 2: `obstacle_id`, frame, timestamp, yêu cầu và kết quả.
8. [ ] Khi có Raspberry Pi/camera CSI: đọc camera, hiệu chuẩn nội tại, kiểm chứng TF.
9. [ ] Chuyển nguồn ảnh sang ROS 2; giữ phần suy luận và định dạng báo cáo có thể tái sử dụng. *(15/11: đã viết package `ros2/amr_vision`; chưa build/chạy trên ROS 2 vì chưa có Ubuntu. Xem `ros2/README.md`.)*
10. [ ] Đồng bộ ảnh–Lidar và ghép đúng detection với cụm vật cản mục tiêu.
11. [ ] Biến đổi vị trí điểm đại diện sang `map`; đo sai số theo điểm chuẩn đã thống nhất.
12. [ ] Tích hợp State Machine, xử lý thành công, unknown, ambiguous, timeout và lỗi cảm biến.
13. [ ] Quản lý ID, hạn chế bản ghi trùng và kiểm thử gặp lại cùng vật.
14. [ ] Tổng hợp số liệu, sơ đồ, hướng dẫn chạy và video demo đồ án.

Mốc gần nhất: chốt vật mẫu công nghiệp và quy tắc nhãn, bắt đầu thu ảnh bằng webcam. Mô hình COCO hiện tại chưa có các lớp công nghiệp đề xuất. Không coi việc tạo sẵn thư mục ROS 2 là đã hoàn thành tích hợp.
