# DAILY_RANK_WORKFLOW.md

## 1. Mục tiêu

Xây dựng module `daily_rank` để tự động thu thập TikTok username/ID của các tài khoản đứng từ hạng `1` đến `99` trong bảng **Daily Ranking**.

Module phải xử lý đúng hai trường hợp:

1. Nhấn vào tài khoản không live và mở trang cá nhân.
2. Nhấn vào tài khoản đang live và TikTok chuyển thẳng vào phòng live.

Không được bỏ sót hạng, đọc trùng hạng hoặc mất vị trí khi quay lại bảng xếp hạng.

---

## 2. Chu trình thực tế

### Bước khởi tạo

1. Nhận một TikTok ID bất kỳ làm tài khoản đầu vào.
2. Mở tài khoản đó.
3. Nếu tài khoản đang live, đi vào phòng live.
4. Nhấn nút thứ hạng ở góc trên bên phải, ví dụ:
   - `Hạng 99+`
   - `Hạng N hằng ngày`
   - `Daily Rank N`
5. Chờ bảng xếp hạng xuất hiện.
6. Chọn tab `Daily Ranking`.
7. Vuốt danh sách lên trên cùng.
8. Bắt đầu xử lý từ hạng `1`.

### Xử lý lần lượt từ hạng 1 đến 99

Với mỗi `current_rank`:

1. Tìm đúng card hoặc row của `current_rank`.
2. Nhấn vào tài khoản đó.
3. Chờ TikTok chuyển màn hình.
4. Xác định màn hình mới là:
   - trang cá nhân;
   - phòng live;
   - hoặc trạng thái chưa xác định.

---

## 3. Trường hợp tài khoản không live

Khi nhấn vào một hạng và TikTok mở trang cá nhân:

1. Chờ trang cá nhân tải ổn định.
2. Đọc TikTok username/unique ID.
3. Không dùng nickname/display name thay cho username.
4. Chuẩn hóa username:
   - bỏ `@` nếu database không lưu ký tự này;
   - bỏ khoảng trắng đầu và cuối;
   - giữ nguyên dấu chấm, gạch dưới và chữ số.
5. Lưu kết quả gồm:
   - `rank`;
   - `username`;
   - `ranking_type = daily`;
   - ngày xếp hạng;
   - thời gian thu thập;
   - trạng thái `NOT_LIVE` hoặc `PROFILE_OPENED`.
6. Đánh dấu hạng đã hoàn thành.
7. Nhấn Back để quay lại bảng xếp hạng.
8. Xác minh bảng `Daily Ranking` đã xuất hiện.
9. Tiếp tục với `current_rank + 1`.

---

## 4. Trường hợp tài khoản đang live

Khi nhấn vào một hạng và TikTok chuyển thẳng vào phòng live:

1. Lưu `recovery_rank = current_rank`.
2. Không nhấn Back ngay.
3. Trong phòng live, nhấn nút:
   - `Hạng N hằng ngày`;
   - `Hạng 99+`;
   - hoặc chuỗi tương đương theo ngôn ngữ thiết bị.
4. Chờ bảng `Daily Ranking` mở lại.
5. Xác nhận tab `Daily Ranking` đang được chọn.
6. Tìm dòng cố định ở dưới cùng của bảng. Ví dụ:

   `99+ | Embes | 33.6K Diamonds to reach No. 99`

7. Nhấn vào dòng cố định này.
8. TikTok sẽ tự cuộn danh sách đến khu vực gần vị trí hiện tại của tài khoản đang live.
9. Chờ cuộn tự động kết thúc.
10. Đọc lại toàn bộ số hạng đang hiển thị.
11. Tìm hạng chưa xử lý nhỏ nhất, ưu tiên từ `recovery_rank`.
12. Tiếp tục chu trình.

### Lưu ý về dòng cố định dưới cùng

Dòng cố định:

- là thông tin thứ hạng của chủ phòng live;
- luôn nằm sát đáy bảng;
- không phải một row trong danh sách đang cuộn;
- không được lưu như một tài khoản của hạng hiện tại;
- chỉ được dùng làm nút điều hướng để TikTok tự cuộn tới vị trí của chủ phòng.

---

## 5. Hạng 1, 2 và 3

Hạng `1`, `2`, `3` có giao diện card lớn và khác với các hạng từ `4` trở đi.

Phải có logic nhận diện riêng cho:

- `rank_1_card`;
- `rank_2_card`;
- `rank_3_card`.

Không được mặc định thứ tự trái sang phải là `1, 2, 3` nếu chưa xác minh giao diện thực tế.

Phải nhận diện bằng số hạng hiển thị, template hoặc mapping theo giao diện đã kiểm tra.

---

## 6. Hạng 4 đến 99

Từ hạng `4` trở đi hiển thị theo từng row.

Quy trình:

1. Đọc các số hạng đang nhìn thấy.
2. Tìm row tương ứng với `current_rank`.
3. Nhấn row đó.
4. Sau khi quay lại bảng:
   - nếu hạng tiếp theo vẫn đang hiển thị thì nhấn trực tiếp;
   - nếu không, vuốt vừa đủ để hiện hạng tiếp theo.
5. Sau mỗi lần vuốt phải đọc lại số hạng thực tế.
6. Không điều khiển chỉ bằng số lần vuốt cố định.

---

## 7. Trạng thái bắt buộc

Module phải lưu tối thiểu:

```python
current_rank: int
last_success_rank: int
last_success_username: str | None
ranking_date: str
ranking_type: str = "daily"
current_screen: str
recovery_rank: int | None
retry_count: int
collected_ranks: set[int]
failed_ranks: set[int]
```

Các loại màn hình:

```text
LIVE_ROOM
DAILY_RANK_PANEL
PROFILE_PAGE
UNKNOWN
```

Rank là nguồn trạng thái chính. Không dùng tọa độ hoặc số lần vuốt làm trạng thái chính.

---

## 8. State machine

```text
INIT
  ↓
OPEN_SEED_ACCOUNT
  ↓
OPEN_DAILY_RANK
  ↓
SCROLL_TO_TOP
  ↓
LOCATE_CURRENT_RANK
  ↓
TAP_CURRENT_RANK
  ↓
DETECT_DESTINATION
  ├── PROFILE_PAGE
  │     ↓
  │   READ_USERNAME
  │     ↓
  │   SAVE_RESULT
  │     ↓
  │   BACK_TO_RANK
  │
  ├── LIVE_ROOM
  │     ↓
  │   OPEN_DAILY_RANK_FROM_LIVE
  │     ↓
  │   TAP_FIXED_HOST_ROW
  │     ↓
  │   RECOVER_VISIBLE_POSITION
  │
  └── UNKNOWN
        ↓
      RETRY_OR_RECOVER

Sau đó:
  ↓
RESUME_NEXT_UNPROCESSED_RANK
  ↓
Nếu rank <= 99: tiếp tục
Nếu rank > 99: kiểm tra kết quả
```

---

## 9. Pseudo-code chính

```python
def run_daily_rank(seed_username: str) -> None:
    state = load_or_create_state(seed_username)

    open_seed_account(seed_username)
    open_daily_rank_panel()
    ensure_daily_tab_selected()
    scroll_to_top()

    while state.current_rank <= 99:
        rank = state.current_rank

        ensure_daily_rank_panel_visible()

        target = locate_rank(rank)
        if target is None:
            recover_rank_position(rank)
            continue

        tap_rank_target(target)
        screen = wait_and_detect_screen()

        if screen == "PROFILE_PAGE":
            username = read_profile_username()

            if username:
                save_rank_result(rank, username, status="NOT_LIVE")
                state.collected_ranks.add(rank)
                state.last_success_rank = rank
                state.last_success_username = username
                go_back_to_daily_rank()
                state.current_rank = get_next_unprocessed_rank(rank + 1)
            else:
                retry_or_mark_failed(rank)

        elif screen == "LIVE_ROOM":
            state.recovery_rank = rank

            open_daily_rank_from_live()
            ensure_daily_tab_selected()
            tap_fixed_host_rank_row()
            wait_until_scroll_stops()

            visible_ranks = detect_visible_ranks()
            state.current_rank = choose_resume_rank(
                visible_ranks=visible_ranks,
                minimum_rank=rank,
                collected_ranks=state.collected_ranks,
            )

        else:
            recover_unknown_screen(rank)

        persist_state(state)

    retry_missing_ranks()
    finalize_run()
```

---

## 10. Chống bỏ sót và đọc trùng

Trước khi lưu:

```python
if rank in collected_ranks:
    do_not_insert_duplicate()
```

Sau mỗi lần khôi phục:

```python
expected_rank = last_success_rank + 1
```

Nếu tool định tiếp tục ở hạng lớn hơn `expected_rank`, phải kiểm tra hạng thiếu trước.

Khi kết thúc:

```python
missing_ranks = set(range(1, 100)) - collected_ranks - failed_ranks
```

Nếu còn hạng thiếu, chạy một vòng retry riêng.

Database nên có unique constraint:

```sql
UNIQUE (ranking_type, ranking_date, rank)
```

---

## 11. Nhận diện màn hình

### LIVE_ROOM

Có thể nhận diện bằng nhiều tín hiệu:

- video live đang chạy;
- nút đóng `X`;
- nút `Join`;
- overlay quà/live;
- nút `Hạng N hằng ngày`.

### DAILY_RANK_PANEL

Có thể nhận diện bằng:

- `Daily Ranking`;
- `Popular LIVE`;
- `Next update`;
- `Ranking history`;
- danh sách số hạng.

### PROFILE_PAGE

Có thể nhận diện bằng:

- username;
- nút Follow;
- Following/Followers/Likes;
- grid video;
- không có bảng Daily Ranking.

### UNKNOWN

Nếu không đủ tín hiệu:

- không nhấn ngẫu nhiên;
- chờ ngắn;
- nhận diện lại;
- retry có giới hạn;
- sau đó mới recovery.

---

## 12. Yêu cầu thao tác UI

- Không dùng một bộ tọa độ tuyệt đối cho mọi thiết bị.
- ROI và điểm tap phải cấu hình theo từng device profile.
- Ưu tiên tọa độ chuẩn hóa theo phần trăm màn hình.
- Sau mỗi tap phải xác minh màn hình kết quả.
- Có debounce.
- Có timeout.
- Có retry giới hạn.
- Không tạo vòng lặp vô hạn.
- Không nhấn `Send Gift`.
- Không tự gửi quà.
- Không tự Follow.
- Không tự Join.
- Không tương tác với nút ngoài phạm vi thu thập ranking.

---

## 13. Kiến trúc đề xuất

Không viết toàn bộ logic vào một function lớn.

Tách thành:

```text
DailyRankController
DailyRankStateStore
DailyRankNavigator
ScreenDetector
RankRowDetector
ProfileReader
LiveRecoveryHandler
DailyRankRepository
```

Interface gợi ý:

```python
class DailyRankController:
    def run(self, seed_username: str):
        ...

class ScreenDetector:
    def detect(self) -> str:
        ...

class RankRowDetector:
    def detect_visible_ranks(self) -> list[int]:
        ...

    def locate_rank(self, rank: int):
        ...

class ProfileReader:
    def read_username(self) -> str | None:
        ...

class LiveRecoveryHandler:
    def recover(self, recovery_rank: int) -> int | None:
        ...
```

---

## 14. Logging bắt buộc

Ví dụ:

```text
[DAILY_RANK] Open ranking panel
[DAILY_RANK] Scroll to top
[DAILY_RANK] Processing rank=1
[DAILY_RANK] Rank=1 opened PROFILE
[DAILY_RANK] Saved rank=1 username=...
[DAILY_RANK] Rank=8 opened LIVE
[DAILY_RANK] Opening Daily Ranking from live
[DAILY_RANK] Tapping fixed host rank row
[DAILY_RANK] Visible ranks after recovery=[6,7,8,9,10]
[DAILY_RANK] Resume from rank=8
[DAILY_RANK] Completed success=97 failed=2
```

Không log token, cookie, mật khẩu hoặc dữ liệu bí mật.

---

## 15. Điều kiện hoàn thành

Chu trình hoàn thành khi tất cả hạng từ `1` đến `99` có trạng thái:

- `SUCCESS`; hoặc
- `FAILED_AFTER_MAX_RETRY`.

Kết quả cuối gồm:

```text
total_expected = 99
total_success
total_failed
missing_ranks
duplicate_ranks
started_at
finished_at
duration
```

---

## 16. Quy tắc dành cho Codex/Claude

Trước khi viết code:

1. Đọc toàn bộ project hiện tại.
2. Tìm các module đang xử lý:
   - ADB;
   - screenshot;
   - OCR;
   - tap/swipe;
   - database;
   - device profile;
   - account collector;
   - daily rank.
3. Tái sử dụng logic hiện có.
4. Không viết lại project từ đầu.
5. Không phá luồng quét rương/túi hiện tại.
6. Tách `daily_rank` thành module riêng.
7. Trước khi sửa, báo:
   - file sẽ thêm;
   - file sẽ sửa;
   - schema database bị ảnh hưởng;
   - rủi ro;
   - kế hoạch test.
8. Nếu yêu cầu nào không ổn định theo TikTok UI, phải phản biện và đề xuất cách nhận diện tốt hơn.
9. Sau khi sửa, phải:
   - chạy test;
   - kiểm tra import;
   - kiểm tra migration;
   - kiểm tra log;
   - liệt kê file đã thay đổi;
   - ghi rõ phần chưa thể kiểm chứng trên thiết bị thật.

---

## 17. Quy tắc quan trọng nhất

1. Rank là nguồn trạng thái chính.
2. Không giả định Back luôn quay đúng vị trí.
3. Không giả định danh sách giữ nguyên scroll position.
4. Khi bị chuyển vào live, mở lại ranking bằng nút `Hạng N hằng ngày`.
5. Dòng cố định dưới cùng chỉ dùng để khôi phục vị trí.
6. Sau recovery phải đọc lại rank đang hiển thị.
7. Không bỏ sót `current_rank`.
8. Không lưu dòng `99+` cố định như row của danh sách.
9. Hạng `1–3` dùng logic riêng.
10. Kết thúc phải kiểm tra đủ hạng `1–99`.
