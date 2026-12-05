# Giao tiếp dự kiến với thành viên 2

Đây là bản đề xuất cần thống nhất, chưa phải giao diện ROS đã triển khai hoặc biên dịch.

## Dữ liệu bạn nhận

- Ảnh và `CameraInfo` có timestamp/frame hợp lệ.
- Scan Lidar hoặc cụm điểm gốc tương ứng vật cản cần kiểm tra.
- TF: `map → odom → base_link`, nhánh Lidar và camera optical.
- Yêu cầu có `obstacle_id`, vị trí/cụm điểm vật cản, frame, timestamp, timeout.

Tọa độ vật cản khác tọa độ robot đứng quan sát. Không lấy các ô inflation làm bề mặt vật. Unknown của costmap là vùng thiếu thông tin, không phải nhãn vật thể lạ.

## Dữ liệu bạn trả

- ID lần quan sát và `obstacle_id`.
- Trạng thái: recognized, unknown, ambiguous, timeout, sensor_error.
- Nhãn, confidence, thời gian ảnh, đường dẫn bằng chứng.
- Điểm đại diện trong `map`, `position_valid`, phương pháp ước lượng và mức bất định nếu có.

Nên dùng action cho quá trình quan sát có thời gian chờ. Thành viên 2 sở hữu điều khiển di chuyển; phần thị giác trả kết quả hoặc lý do chưa đủ bằng chứng. Chỉ gán nhãn khi đã ghép được với đúng vật cản mục tiêu.

Camera 2D không cung cấp trực tiếp độ sâu. Với cấu hình đề tài, vị trí được lấy từ Lidar rồi biến đổi qua TF tại thời điểm đo. Phải hiệu chuẩn camera CSI và ngoại tại thực tế trước khi ghép.
