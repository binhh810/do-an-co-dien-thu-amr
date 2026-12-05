# Test lidar và map tạm — Pi + laptop

Đây là cách test khi chưa có encoder/odom thật: lidar trên Pi gửi `/scan`
qua LAN, laptop chạy SLAM Toolbox và RViz. TF `odom → laser_frame` được giữ cố
định làm mốc; SLAM dùng scan matching để ước lượng chuyển động. Map có thể trôi
khi di chuyển nhanh, quay mạnh hoặc ở nơi ít đặc trưng. Không dùng chế độ này
để đánh giá odom hay chạy Nav2. Không chạy đồng thời bringup robot/SLAM khác.

## 1. Cắm thiết bị

- Pi có nguồn, nối LAN với laptop; laptop bật chia sẻ mạng LAN như lần test trước.
- Cắm lidar vào cổng USB xanh phía trên của Pi, đúng cổng đã ghi trong `deploy/ports.env`.
- Giữ mặt phẳng quét nằm ngang và tránh che cửa quét.

## 2. Bật lidar trên Pi

Mở terminal trên laptop:

```bash
ssh binhh@10.42.0.177
bash ~/ros2_ws/src/diff_drive_robot/deploy/start_lidar_map_test.sh
```

Nhập mật khẩu SSH nếu được hỏi. Giữ terminal này mở. Chờ dòng `Lidar has started!`.
IP trên là địa chỉ Pi lần test này; DHCP có thể cấp IP khác sau khi nối lại mạng.
Nếu đang ở terminal VS Code Remote SSH trên Pi thì bỏ qua lệnh `ssh`.

Script dùng cổng USB theo vị trí vật lý, baud 115200 và số điểm cố định để SLAM
nhận hình học scan nhất quán. Không chạy thêm `start_lidar.sh` cùng lúc.

## 3. Bật map và RViz trên laptop

Mở terminal **cục bộ trên laptop**, không phải terminal SSH của Pi:

```bash
bash ~/ros2_ws/src/diff_drive_robot/deploy/start_lidar_mapping_view.sh
```

Không cần build lại package để chạy các script test này. RViz mở với Fixed Frame
`map`, Map `/map` và LaserScan `/scan`. Chờ vài giây để map xuất hiện. Lần test
thực tế đạt khoảng 12 Hz và 330 điểm/scan. Có thể dịch chuyển chậm, luôn giữ
lidar ngang; chưa có odom bánh nên sai lệch có thể tích lũy.

## 4. Xóa map tạm và test lại

Nhấn **Ctrl+C ở terminal laptop chạy map**, chờ các node thoát rồi chạy lại
`start_lidar_mapping_view.sh`. SLAM tạo map mới từ đầu; lidar trên Pi vẫn chạy.

## 5. Tắt toàn bộ

Nhấn **Ctrl+C ở terminal laptop chạy map**, rồi **Ctrl+C ở terminal Pi chạy lidar**.
Không dùng `map_saver` hoặc nút lưu map. Map chỉ nằm trong RAM và mất khi SLAM
thoát; các file YAML/RViz được lưu chỉ là cấu hình, không phải bản đồ.

## Khi chưa thấy scan/map

- Kiểm tra nguồn Pi, dây LAN và đúng cổng USB lidar; cả hai máy dùng ROS_DOMAIN_ID=0.
- Không rút dây LAN trong lúc test; mất LAN sẽ ngừng truyền scan sang laptop.
- Nếu Pi chậm và terminal đứng lâu, kiểm tra tải thẻ nhớ/cập nhật nền trước khi mở
  thêm phiên. Lần test trước Pi từng chờ ghi dữ liệu xuống thẻ nhiều phút.
- Chỉ chạy một driver lidar và một SLAM. Không mở thêm phiên để reset map.
