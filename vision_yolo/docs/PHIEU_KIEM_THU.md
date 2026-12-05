# Phiếu kiểm thử webcam

Mỗi dòng là một lần thử có vật thực tế được biết trước. Đo khoảng cách, ghi ánh sáng và nhấn S để lưu minh chứng. Giữ cả kết quả sai và bỏ sót. `event_id` nằm trong tên file JSON ở `outputs`.

| Lần thử | Vật thực tế | Khoảng cách (m) | Góc nhìn / ánh sáng | Nhãn dự đoán | Confidence | Đúng / nhầm / bỏ sót | event_id | Ghi chú |
|---|---|---|---|---|---|---|---|---|
| 1 | | | | | | | | |
| 2 | | | | | | | | |
| 3 | | | | | | | | |

Bắt đầu bằng khoảng 10–15 ảnh đa dạng mỗi lớp để tìm lỗi. Bộ khảo sát này chưa đủ để kết luận mô hình hoạt động tốt trong mọi điều kiện. Không lấy nhiều ảnh gần giống nhau rồi chia vào cả train và test.

Tọa độ bounding box chỉ là pixel. Chưa có tọa độ mét hoặc kết luận vật đứng yên.
