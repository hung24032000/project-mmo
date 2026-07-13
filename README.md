# TikTok Chest Tool - FINAL COMPLETE V12

Bản final này đã ghép đầy đủ các phần sửa mới nhất:

- Detect rương/túi bằng Android ADB + OpenCV template matching.
- ROI tự scale theo phần trăm màn hình, dùng được nhiều máy hơn.
- Chống báo nhầm khi live đã kết thúc.
- Debounce icon: chụp nhiều frame, đủ số frame mới xác nhận.
- Logic final: **tối đa 2 lần quét / 1 rương**.
- Bỏ logic Scheduled Alert không quét lại.
- Top Accounts tính theo **chu kỳ rương mới**, không cộng lặp cùng một rương.
- Dashboard giao diện mới đẹp hơn, có KPI cards.
- UI chọn ngôn ngữ thiết bị/worker:
  - Tiếng Việt
  - English
  - ภาษาไทย
- Worker tự đồng bộ ngôn ngữ từ server.

## 1. Cài đặt

Project này dùng **PostgreSQL**. Không dùng SQLite/SQL Server.

```bash
pip install -r requirements.txt
copy .env.example .env
```

Tạo database PostgreSQL tên `chest_tool` trước khi chạy server:

```bash
createdb -U postgres chest_tool
```

Sau đó mở `.env` và kiểm tra các biến:

```env
DB_ENGINE=postgresql
DB_HOST=localhost
DB_PORT=5432
DB_NAME=chest_tool
DB_USER=postgres
DB_PASSWORD=
DB_SSLMODE=prefer
```

Hoặc chạy:

```bat
install.bat
```

## 2. Sửa danh sách account

Mở:

```text
data\accounts.csv
```

Ví dụ:

```csv
username,group,priority_score
judoki22,A,100
```

Không ghi dấu `@`.

## 3. Chạy server

```bash
python -m server.app
```

Hoặc chạy:

```bat
run_server.bat
```

Dashboard:

```text
http://127.0.0.1:5050/dashboard
```

Chọn ngôn ngữ thiết bị:

```text
http://127.0.0.1:5050/language-settings
```

## 4. Chạy worker

Mở CMD khác:

```bash
python -m worker.worker --worker-id worker_01
```

Hoặc chạy:

```bat
run_worker_01.bat
```

## 5. Logic quét final

```text
Lần 1 thấy rương còn 08:00
→ hẹn lần 2 vào khoảng còn 02:00

Lần 2 mở live quét lại để xác minh
→ nếu <=120s thì gửi Telegram
→ sau đó cooldown, không quét lần 3 cùng rương
```

Nếu lần đầu đã thấy rương còn <=120s:

```text
→ gửi Telegram ngay
```

Nếu có rương nhưng không đọc được countdown:

```text
→ quét lại sau 120s
```

## 6. Cấu hình quan trọng trong .env

```env
ALERT_COUNTDOWN_MAX_SECONDS=120
ALERT_TARGET_SECONDS=120
COUNTDOWN_SAFETY_SECONDS=5
MISS_DOWNGRADE_THRESHOLD=5
HOT_AFTER_CHEST_MINUTES=30
HOT_SCAN_INTERVAL_MINUTES=2
HOT_POST_CHEST_RESCAN_SECONDS=20
POST_ALERT_COOLDOWN_SECONDS=180
EARLY_RESCAN_MIN_SECONDS=20
CHEST_UNKNOWN_RESCAN_SECONDS=120
SAME_CHEST_END_TOLERANCE_SECONDS=90
NEW_CHEST_MIN_JUMP_SECONDS=180
CHEST_END_GRACE_SECONDS=45
```

## 7. Group ảnh hưởng chu kỳ quét

```text
A = 2 phút
B = 10 phút
C = 50 phút
D = 300 phút
```

Group chỉ ảnh hưởng khi chưa thấy rương / không live / lỗi.

Khi đã thấy rương và đọc được countdown, tool ưu tiên lịch theo countdown.

## 8. Nếu dashboard lỗi do PostgreSQL

Project này dùng PostgreSQL database `chest_tool`. Không xóa file SQLite cũ vì project không còn dùng SQLite.

Kiểm tra theo thứ tự:

```bash
python health_check.py
```

Nếu lỗi database, kiểm tra:

```text
1. PostgreSQL service đã chạy chưa
2. Database chest_tool đã tồn tại chưa
3. .env có đúng DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD chưa
4. requirements đã cài psycopg2-binary chưa
```

Tạo database nếu chưa có:

```bash
createdb -U postgres chest_tool
```

Sau đó chạy lại server để project tự tạo/cập nhật bảng cần thiết.

## 9. Lưu ý an toàn

Tool này chỉ theo dõi, đọc thông tin và gửi cảnh báo Telegram.
Không tự nhận rương, không tự tham gia, không tự thao tác nhận quà.
# project-mmo
