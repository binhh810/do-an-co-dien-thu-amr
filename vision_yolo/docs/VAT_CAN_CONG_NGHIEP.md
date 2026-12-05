# Phạm vi vật cản công nghiệp đề xuất

Người dùng chọn hướng công nghiệp. Giả định ban đầu là AMR tuần tra trong kho hoặc nhà xưởng. Danh sách sau là đề xuất để chốt với nhóm, chưa phải bộ lớp đã huấn luyện.

| Vật thể | Nhãn đề xuất | Kịch bản |
|---|---|---|
| Thùng carton | `cardboard_box` | Kiện hàng đặt trên lối đi |
| Thùng nhựa công nghiệp / sọt nhựa | `plastic_crate` | Khay/thùng chứa linh kiện bị đặt sai vị trí |
| Pallet gỗ hoặc nhựa | `pallet` | Pallet để ở hành lang vận chuyển |
| Thùng phuy | `drum` | Thùng chứa dạng phuy đặt chắn đường |
| Cọc tiêu | `traffic_cone` | Vật đánh dấu khu vực trên đường tuần tra |

Cả năm nhãn trên không có trong danh sách COCO của mô hình YOLO11n đang dùng. Cần thu thập dữ liệu, gán nhãn và huấn luyện bổ sung trước khi kỳ vọng mô hình trả đúng các nhãn này. Không thể thêm nhãn bằng cách chỉ sửa tên trong config.

Nguồn đối chiếu: https://raw.githubusercontent.com/ultralytics/ultralytics/main/ultralytics/cfg/datasets/coco.yaml

## Điều kiện chọn vật thật

- Vật phải phù hợp với môi trường kho/xưởng và có thể chuẩn bị để kiểm thử.
- Kiểm tra chiều cao lắp Lidar và mặt phẳng quét trước khi chốt. Pallet thấp có thể bị Lidar quét phía trên và bỏ sót. Nếu cấu hình không quan sát được pallet, cân nhắc thay bằng xe đẩy hàng `hand_trolley` hoặc điều chỉnh cấu hình cảm biến.
- Không dùng ảnh vật thu nhỏ để suy ra kết quả chính xác trên vật thật. Camera trên robot cần được kiểm tra ở độ cao/góc lắp thực tế.
- Thùng carton và thùng nhựa được gán nhãn riêng; pallet chỉ là phần pallet nhìn thấy, không tự động bao cả chồng hàng phía trên.

## Phần mở rộng

Xe đẩy hàng `hand_trolley`, xe nâng `forklift` chỉ thêm khi đủ dữ liệu và thời gian kiểm thử. Người `person` có nhãn sẵn và có thể là đối tượng kiểm tra bổ sung; không đưa mặc định vào nhóm vật cản tĩnh chỉ vì người đang đứng trong một ảnh.

## Logic hệ thống

Lidar phát hiện vật cản mới so với bản đồ nền; camera xác định loại; theo dõi vị trí theo thời gian để xác nhận đứng yên trong khoảng quan sát. Khi không đủ bằng chứng nhận diện/ghép, trả trạng thái `unknown` hoặc `ambiguous`, không suy ra vùng trống.

## Bước tiếp theo

1. Chốt danh sách theo vật mẫu thực tế và độ cao Lidar cùng thành viên 2.
2. Bắt đầu thu ảnh thùng carton và thùng nhựa bằng webcam, có nhiều góc, khoảng cách, nền và ánh sáng.
3. Chốt quy tắc gán nhãn, sau đó thu đủ các lớp sẽ huấn luyện. Tách tập kiểm thử theo cảnh/buổi quay.
4. Huấn luyện mô hình riêng và đánh giá từng lớp; sau đó kiểm chứng lại bằng camera CSI và robot thật.

Chương trình webcam hiện tại vẫn là bản kiểm tra luồng ảnh, chưa phải mô hình nhận diện công nghiệp đã hoàn thiện.
