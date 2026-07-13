# Daily Rank Code Map

Tài liệu này giải thích phần code đang phụ trách luồng `daily_ranking`.
Mục tiêu là để người vận hành và agent cùng nhìn được: đoạn nào mở bảng,
đoạn nào tap row, đoạn nào đọc username, đoạn nào xử lý live/non-live, và lỗi
hiện tại đang xuất hiện ở đâu.

## File chính

### `new_id_collector/daily_rank.py`

Đây là state machine mới cho luồng Daily Ranking. File này cố tình tách khỏi
luồng LIVE feed để có thể sửa/backup daily_rank mà không phá scanner cũ.

Các khối quan trọng:

#### `DailyRankState`

Lưu trạng thái hiện tại của một phiên daily_rank.

Nó ghi các thông tin như:

- `seed_username`: seed live được dùng để mở bảng.
- `current_rank`: rank đang xử lý dở.
- `last_success_rank`: rank gần nhất đọc username thành công.
- `last_success_username`: username gần nhất đọc thành công.
- `collected_ranks`: các rank đã lấy được username.
- `failed_ranks`: các rank đã thử quá số lần nhưng thất bại.
- `live_ranks`: các rank bị nhận diện là đang live và đang được defer.

State được lưu ở:

```text
data/daily_rank_state_<device>.json
```

#### `DailyRankTrace`

Ghi nhật ký từng bước dạng JSONL để debug trên thiết bị thật.

Trace được lưu ở:

```text
data/daily_rank_trace_<device>.jsonl
```

Mỗi dòng là một event, ví dụ:

- `run_start`: bắt đầu phiên.
- `open_failed`: không mở được seed/ranking.
- `rank_target`: tọa độ chuẩn bị tap cho rank.
- `rank_live_check`: kết quả kiểm tra avatar có live hay không.
- `rank_result`: sau khi tap row, đọc được username/surface gì.
- `pass2_deferred`: các live rank tạm defer.
- `run_done`: tổng kết phiên.

Trace này là nguồn chính để phân tích vì TikTok UI không đọc được đầy đủ bằng
uiautomator.

#### `DailyRankNavigator`

Lớp bọc các thao tác Android/UI đang có trong `LiveCrawler`.

Nó không tự hiểu business logic rank, chỉ làm các việc như:

- mở seed live và ranking panel;
- scroll về đầu bảng;
- tap một rank target;
- đọc username sau khi tap;
- back/force close panel;
- mở lại ranking từ live hiện tại.

Các hàm quan trọng:

- `open_seed_or_feed()`: mở live của seed và mở bảng Daily. Hiện tại không fallback
  sang feed để tránh lấy nhầm bảng.
- `tap_rank_target()`: tap tọa độ row/podium, đợi UI, đọc username, store nếu hợp lệ.
- `close_after_read()`: bấm Back sau khi đọc xong.
- `force_close_panel()`: bấm Back thêm khi phát hiện stale/duplicate panel.
- `reopen_from_current_live()`: cố mở lại bảng Daily nếu đang nằm trong live room.

Điểm nghi ngờ hiện tại:

- `close_after_read()` và `force_close_panel()` dùng Back nhưng Back trên Lynx
  overlay không ổn định. Test thật cho thấy sau rank 7, panel/room context bị
  lệch, rank 8/9 đọc lại username cũ.

#### `RankRowDetector`

Tính tọa độ cần tap cho từng rank.

TikTok ranking panel là Lynx overlay, uiautomator không đọc được row đầy đủ, nên
hiện tại phải dùng tọa độ theo phần trăm màn hình.

Logic hiện tại:

- Rank 1–3: tap vùng podium.
- Rank 4–6: tap các row đầu dưới podium.
- Từ rank 7 trở đi:
  - scroll một lần để clear podium;
  - dùng vùng row đều nhau;
  - scroll từng bước nhỏ với overlap.

Các config liên quan nằm trong `data/live_crawler_device_settings.json`:

- `podium`
- `first_row_y_percents`
- `row_y_percents`
- `row_area_top_y_percent`
- `row_area_bottom_y_percent`
- `scroll_rank_step`
- `visible_rows`

Điểm đang thử:

- `scroll_rank_step=2` để mỗi lần scroll chỉ tiến khoảng 2 row, giữ overlap để
  tránh bỏ qua account.

#### `LiveRecoveryHandler`

Đây là logic cũ để hồi phục khi tap một row mà nhảy vào live room.

Hiện luồng pass 1 đang tránh rủi ro bằng cách detect avatar live trước và defer,
vì recovery từ live vẫn chưa đủ ổn định.

#### `DailyRankController`

Đây là bộ điều phối chính của daily_rank.

Luồng chính:

1. `run()`
   - mở seed live;
   - mở ranking panel;
   - scroll về top;
   - chạy pass 1;
   - tùy config mới chạy pass 2 hay defer live ranks.

2. `pass1_collect_non_live()`
   - đi rank từ 1 đến `max_rooms`;
   - tìm tọa độ rank;
   - kiểm tra avatar live;
   - nếu live thì thêm vào `live_ranks`;
   - nếu không live thì tap row và đọc username;
   - nếu duplicate/stale thì retry;
   - nếu quá retry thì đánh failed.

3. `pass2_collect_live()`
   - xử lý các rank đã bị defer do live.
   - hiện tại mặc định tắt bằng `process_live_pass2=false`.

Lý do pass 2 đang tắt:

- ảnh và test thật cho thấy khi đụng live row, app có thể rơi vào:
  - live room;
  - multi-host live;
  - profile card;
  - loading sheet;
  - Home/For You;
  - stale panel.
- Nếu cứ cố chạy pass 2, dễ ghi sai hoặc mất anchor bảng.

## File phụ trách Android/UI

### `new_id_collector/live_crawler.py`

File này chứa helper dùng chung cho LIVE feed và daily_rank.

Các khối daily_rank quan trọng:

#### `DEFAULT_DEVICE_SETTINGS["ranking"]`

Default config cho tọa độ ranking.

Các key cần chú ý:

- `row_x_percent`: x để tap tên/row.
- `avatar_x_percent`: x vùng avatar dùng để detect live ring.
- `avatar_ring_radius_px`: bán kính vòng avatar để đo màu hồng.
- `live_pink_ratio_threshold`: ngưỡng nhận diện live.
- `daily_top_tab_x_percent/y_percent`: tọa độ tab top “Bảng xếp hạng hằng ngày”.
- `daily_chip_x_percent/y_percent`: tọa độ chip dưới “Bảng xếp hạng hằng ngày”.
- `scroll_rank_step`: số row ước tính mỗi lần scroll.
- `process_live_pass2`: bật/tắt pass 2 xử lý live rows.

#### `open_seed_live()`

Mở URL live của seed:

```text
https://www.tiktok.com/@<seed>/live
```

Nếu seed không live, daily_rank dừng để tránh lấy nhầm ranking từ phòng khác.

#### `find_rank_entry_pill()`

Tìm pill ranking ở live room.

Ưu tiên pill Daily thật. Nếu không đọc được XML và `allow_fallback=true`, nó dùng
tọa độ fallback.

Điểm cần chú ý:

- Test với `vanha_1626` mở bằng `fallback_rank_pill`, nghĩa là XML không đọc được
  pill thật lúc đó. Sau này nên có thêm xác nhận bằng ảnh để đảm bảo đang đúng
  bảng Daily.

#### `ensure_daily_ranking_chip()`

Sau khi mở bảng, hàm này tap:

1. top tab “Bảng xếp hạng hằng ngày”;
2. sub-chip “Bảng xếp hạng hằng ngày”.

Mục tiêu: nếu lỡ đang ở Popular/Thịnh hành hoặc tier tab thì kéo về Daily.

#### `avatar_ring_pink_ratio()` và `rank_avatar_is_live()`

Chụp screenshot rồi đo tỷ lệ pixel hồng quanh avatar.

Nếu tỷ lệ hồng vượt ngưỡng thì xem row đó là account đang live.

Screenshot live-check nằm ở:

```text
data/live_crawler_<device>_livecheck.png
```

#### `scroll_ranking_next_page()`

Scroll list ranking theo chiều cao row thay vì lực cố định.

Công thức:

```text
row_height = (row_area_bottom - row_area_top) / visible_rows
distance = row_height * scroll_rank_step
```

Hiện log thêm:

```text
[rank-scroll] visible_rows=5 step=2 row_height=99.2 y=1376->1177 duration=420ms
```

#### `read_username_after_row_tap()`

Sau khi tap rank row, hàm này phân loại surface:

- `panel`: mở profile panel, đọc username trực tiếp.
- `room`: bị nhảy vào live room, tap avatar/header để mở profile rồi đọc username.
- `none`: không đọc được panel hoặc room.

Đây là đoạn cực quan trọng vì lỗi stale/duplicate thường xuất hiện ở đây.

#### `store_username()`

Ghi username qua `DiscoveryWriter`.

Không ghi trùng trong cùng phiên vì có `self.seen`.

## Config thiết bị

### `data/live_crawler_device_settings.json`

Config riêng cho thiết bị `R9JR207306J`.

Các giá trị đang test:

```json
"scroll_rank_step": 2,
"process_live_pass2": false
```

Ý nghĩa:

- Scroll chậm hơn, overlap nhiều hơn.
- Tạm chưa xử lý live rank pass 2 để tránh mất bảng khi pass 1 chưa ổn định.

## Test gần nhất với seed `vanha_1626`

Command:

```powershell
python -u -m new_id_collector.feed_live --device R9JR207306J --mode daily_ranking --seed vanha_1626 --max-rooms 15 --room-wait 4
```

Kết quả trước khi dừng thủ công:

- Collected:
  - rank 1 -> `vanha_1626`
  - rank 2 -> `fvgowsjlisvd4g`
  - rank 3 -> `_diu.yu_6666`
  - rank 6 -> `lina..9x`
  - rank 7 -> `gmzcy5`
- Deferred live:
  - rank 4
  - rank 5
- Failed/stuck:
  - rank 8
  - rank 9
  - rank 10
  - rank 11
  - rank 12

State lúc dừng:

```json
{
  "current_rank": 13,
  "last_success_rank": 7,
  "last_success_username": "gmzcy5",
  "collected_ranks": [1, 2, 3, 6, 7],
  "failed_ranks": [8, 9, 10, 11, 12],
  "live_ranks": [4, 5]
}
```

## Root cause đang thấy

Sau rank 7, UI bị lệch trạng thái:

- rank 8 đọc lại `gmzcy5`;
- retry rank 8 lại đọc `vanha_1626` với `surface=room`, `anchor_rank=1`;
- rank 9 tiếp tục đọc lại `vanha_1626`;
- rank 10–12 chuyển sang `surface=none`.

Điều này cho thấy:

1. Duplicate guard đang làm đúng: nó chặn ghi sai username.
2. Nhưng recovery sau duplicate/stale chưa đủ tốt.
3. Back/force-close không đảm bảo quay về đúng Daily ranking panel.
4. Cần thêm bước xác nhận màn hình/board trước khi tap rank tiếp theo.

## Hướng xử lý tiếp theo

Ưu tiên sửa theo thứ tự nhỏ:

1. Sau mỗi `duplicate/stale`, không chỉ `force_close_panel()` rồi tap lại ngay.
   Cần xác nhận đang ở Daily panel; nếu không chắc, reopen seed/ranking và
   scroll lại từ top.
2. Sau mỗi `surface=room` duplicate, không retry cùng tọa độ ngay. Đây là dấu
   hiệu đã rơi về live seed/room; cần gọi recovery board rõ ràng.
3. Trước mỗi `tap_rank_target`, thêm check ảnh hoặc UI marker để xác nhận vẫn
   đang ở ranking panel.
4. Sau khi pass 1 ổn đến 15/30, mới bật lại `process_live_pass2=true` để xử lý
   rank 4/5 live.

