# File BAT chạy tất cả Android Device

Có 2 file:

1. run_all_devices.bat
- Chạy server
- Sau đó tự mở worker cho tất cả device đang ở trạng thái `device`

2. run_workers_only_all_devices.bat
- Chỉ chạy worker cho tất cả device
- Dùng khi server đã chạy sẵn

## Cách dùng

Copy 2 file `.bat` vào thư mục project, cùng cấp với:

server
worker
config.py
.env

Sau đó double click:

run_all_devices.bat

## Lưu ý quan trọng

Trong `.env` nên để:

ANDROID_DEVICE_ID=

Không ghi nhiều device trong `.env`.

File BAT sẽ tự set riêng từng device:

set ANDROID_DEVICE_ID=<device_id>

## Kiểm tra device

Trước khi chạy, có thể kiểm tra:

adb devices

Cần hiện dạng:

90b34970    device
d95ed9da    device

Nếu hiện `unauthorized`, mở điện thoại bấm Allow USB Debugging.
