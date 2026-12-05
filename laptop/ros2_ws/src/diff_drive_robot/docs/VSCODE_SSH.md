# VS Code SSH tới Pi — cấu hình sửa ngày 2026-10-21

Trên laptop, dùng một tên kết nối **pi-robot**:

```bash
bash ~/ros2_ws/src/diff_drive_robot/deploy/open_pi_vscode.sh
```

Hoặc trong VS Code: `Remote-SSH: Connect to Host…` → `pi-robot`.
Workspace trên Pi là `/home/binhh/ros2_ws`; source robot ở `src/diff_drive_robot`.
Không cần bật lidar hay ROS để mở source.

## Nguyên nhân đã quan sát

- Cấu hình đường dẫn server cũ chỉ áp dụng cho IP `10.42.0.177`.
  Kết nối bằng `raspberrypi.local` bỏ qua cấu hình đó và lại cài server ở nơi khác.
  Log lần lỗi ghi tải server 151 giây, sau đó chờ extension host thêm khoảng 69 giây.
- Pi có lúc chờ I/O thẻ nhớ trên 90%, hơn 500 MB dữ liệu chờ ghi. Khi đó cả
  driver ROS và sudo cũng chậm; đây không chỉ là lỗi giao diện VS Code.
- Cấu hình `pi` trước đây trỏ tới IP Wi-Fi cũ, không phải kết nối LAN hiện tại.

## Cấu hình hiện tại

- Các alias `pi-robot`, `pi`, `raspberrypi.local`, `10.42.0.177` cùng trỏ tới
  `raspberrypi.local`, ưu tiên IPv4. mDNS theo địa chỉ mới nếu DHCP đổi IP.
- Đăng nhập bằng khóa riêng cho Pi, `~/.ssh/id_ed25519_pi_robot` trên laptop,
  quyền 0600. Không chia sẻ file khóa riêng; khóa công khai đã thêm vào Pi.
- SSH keepalive 15 giây, tối đa ba lần không trả lời; socket riêng trong
  `~/.ssh/control`, tồn tại 10 phút sau phiên cuối. Không còn phụ thuộc socket
  tạm `/tmp/codex-diff-drive-pi-ssh` của buổi hỗ trợ.
- VS Code Remote SSH dùng `useExecServer=false`; tất cả alias có cùng
  `serverInstallPath=/home/binhh`. Với chế độ này server nằm trong
  `/home/binhh/.vscode-server/bin/<commit>`. Khi VS Code cập nhật sang commit mới,
  lần đầu vẫn cần cài server tương ứng; tải qua laptop thay vì tải trực tiếp từ Pi.
- Workspace trên Pi bỏ theo dõi/tìm kiếm các cây build, install, log, .pio,
  .git, __pycache__; không tự chạy CMake khi mở. Các file vẫn còn trên ổ.

Không tắt cập nhật bảo mật. Không xóa source hay cài lại ROS.

## Nếu kết nối lại bị chậm

```bash
ssh pi-robot
```

Nếu SSH cũng chậm, kiểm tra LAN/nguồn và tải thẻ nhớ. Nếu SSH nhanh nhưng VS Code
chậm, xem `View → Output → Remote - SSH` và kiểm tra có đang cài server cho
phiên bản VS Code mới không. Tránh mở nhiều lần trong lúc server đang cài.

Nếu `raspberrypi.local` không phân giải được, xác định IP hiện tại của Pi rồi
sửa `HostName` của nhóm alias trong `~/.ssh/config`. Không tạo thêm bộ alias
với các cấu hình server khác nhau.

Bản sao trước khi sửa:
`~/.ssh/config.before-20261021-fix` và
`~/.config/Code/User/settings.json.before-20261021-pi-fix` trên laptop;
`~/.ssh/authorized_keys.before-pi-robot-fix` trên Pi nếu trước đó có authorized_keys.
Không thể bảo đảm phần mềm sẽ không bao giờ chậm: mất LAN, thiếu nguồn hoặc
thẻ nhớ nghẽn/hỏng vẫn cần kiểm tra riêng.
