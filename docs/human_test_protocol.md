# T06/T16 — Protocol đo người dùng

## Mục đích và trạng thái

Tài liệu này định nghĩa cách thu thập bằng chứng cho:

- **T06 — manual baseline:** thời gian làm manual và số frame phải sửa.
- **T16 — manual vs tool:** so sánh cùng một task giữa quy trình manual và quy trình dùng prediction/BEV.

Các dòng đang có trong [`results/manual_baseline.csv`](../results/manual_baseline.csv) và [`results/user_test.csv`](../results/user_test.csv) chỉ là `planned/blocked`. Chúng không phải số đo và ô trống không có nghĩa là 0. Không được tính trung bình, time saved hay edit reduction trước khi có quan sát thật và `evidence_path`.

## Contract cố định

| Clip OpenScene | Tình huống | Frame index | `track_token` |
|---|---|---:|---|
| `ego-stationary` | ego đứng yên, xe mục tiêu di chuyển | 0–40 | `c9d09ed9289659c3` |
| `ego-turn` | ego đổi hướng mạnh | 200–240 | `284e02c314dc5d3b` |
| `moving-vehicle` | ego đi gần thẳng, xe mục tiêu di chuyển | 240–280 | `d5338ab6d5255f2a` |
| `near-stationary-vehicle` | ego di chuyển, xe mục tiêu gần như đứng yên | 440–480 | `b3ac1610e15b54fa` |

Contract lấy từ `data/openscene/demo_clips.json`. Mỗi task có 41 frame và đúng 8 camera (`CAM_F0`, `CAM_B0`, `CAM_L0`, `CAM_L1`, `CAM_L2`, `CAM_R0`, `CAM_R1`, `CAM_R2`); `frame_start` và `frame_end` trong CSV là index trong clip (0–40), còn `track_token` là `object_id` trong artifact. Nếu thiếu ảnh/PCD/camera hoặc artifact không mở được, giữ task ở trạng thái `blocked`; không thay clip sau khi xem kết quả.

OpenScene hiện có offline BEV hỗ trợ review và kéo/sửa cuboid; artifact phải được dựng từ `scripts/run_openscene_demo.py`, `scripts/run_propagation.py` và `scripts/build_bev.py`. T06/T16 chỉ đo trên viewer đã mở được và có thể lưu bản sửa. Các kết quả T10/T22 chỉ là evidence thuật toán, không thay cho human timing.

Tập keyframe phải được ghi trước khi đo. Dùng gap 4 giây trên 2 Hz: clip index `0, 8, 16, 24, 32, 40` (6 keyframe). Đây là packet được cung cấp cho condition tool, không phải số frame người dùng đã vẽ. Dùng cùng packet và quality check cho hai arms.

## Người tham gia và thứ tự

- Dùng ID giả như `p-01`, không ghi tên, email hoặc dữ liệu cá nhân.
- Mỗi repetition dùng cùng participant, scene, object, frame range, keyframe packet và quality check.
- T16 có hai condition: `manual` và `tool`. Counterbalance thứ tự: một nửa participants làm `manual → tool`, nửa còn lại `tool → manual`.
- Cho phép một lượt practice ngoài dữ liệu chính. Ghi interruption hoặc trial bị loại trong `notes`; không âm thầm xóa thời gian.
- Người quan sát ghi lại browser, commit/viewer version và đường dẫn evidence cùng ngày đo.

## Chuẩn bị

1. Checkout commit đang được kiểm thử; không đổi code/viewer giữa hai arms của một cặp.
2. Chuẩn bị đúng clip/track/frame packet và mở `results/openscene-bev/<clip>/bev.html` hoặc artifact OpenScene tương đương.
3. Kiểm tra đủ 8 camera, point cloud, GT/prediction, chức năng kéo/sửa và nút lưu bản sửa trước khi bắt đầu.
4. Kiểm tra task sheet, quality check và nơi lưu evidence trước khi bắt đầu.
5. Không để participant thấy kết quả của arm còn lại hoặc số liệu benchmark trước khi hoàn thành lượt.

Tái tạo artifact OpenScene theo [T21a](../handoffs/T21a.md), thay `<clip>` bằng một clip trong contract:

```powershell
.\.venv\Scripts\python.exe scripts/setup_openscene_demo.py --verify-existing --root data/openscene
.\.venv\Scripts\python.exe scripts/run_openscene_demo.py --data data/openscene --clip near-stationary-vehicle --out results/openscene
.\.venv\Scripts\python.exe scripts/run_propagation.py --manifest results/openscene/near-stationary-vehicle/manifest.json --keyframes results/openscene/near-stationary-vehicle/keyframe_boxes.json --gt results/openscene/near-stationary-vehicle/gt.json --out results/openscene-bev/near-stationary-vehicle/propagation
.\.venv\Scripts\python.exe scripts/build_bev.py --data data/openscene --run results/openscene/near-stationary-vehicle --predictions results/openscene-bev/near-stationary-vehicle/propagation/fixed --out results/openscene-bev/near-stationary-vehicle/bev.html
```

Các thư mục output là generated/local. Chúng không tự trở thành evidence chỉ vì command chạy thành công.

## Ranh giới bấm giờ

- **Start:** observer/participant nhận lệnh “bắt đầu” sau khi task packet và cửa sổ đã sẵn sàng.
- **Stop:** toàn bộ frame trong phạm vi đã được xử lý, quality check tối thiểu đã hoàn thành và output đã được save theo task sheet.
- Ghi interruption, setup, lỗi trình duyệt và thời gian nghỉ riêng; không trừ chúng sau khi xem kết quả.
- `duration_s` là thời gian elapsed giữa start và stop, không làm tròn để đạt mục tiêu dưới 3 giây.
- T21a có một phép đo riêng: mở HTML → thấy point cloud và box đầu tiên. Không dùng phép đo này thay cho thời gian annotation T06/T16.

## Định nghĩa thao tác

- `drawn_frames`: frame người tham gia phải tạo cuboid từ đầu.
- `edited_frames`: frame người tham gia thay đổi cuboid đã có trước khi accept.
- `accepted_auto_frames`: frame dùng prediction/tool và được giữ sau review.
- `rejected_auto_frames`: frame có prediction/tool nhưng bị loại hoặc phải vẽ lại.
- `correction_actions`: số hành động sửa được thống nhất trước khi đo; ví dụ một lần thay center/yaw/dimension trên một frame là một action. Không đổi định nghĩa giữa arms.
- Keyframe luôn được tính là frame người dùng phải xác nhận trong quality check; ghi policy trong task sheet.

## CSV contract

`manual_baseline.csv` dùng các trường `record_id`, status, participant/task/scene/object, frame range, keyframe count, timestamps/duration, draw/edit counts, evidence và notes.

`user_test.csv` thêm `condition`, order/repetition, accepted/rejected auto frames, correction actions và `quality_check_ref`. Một trial measured phải có cặp `manual` và `tool` với cùng participant/task/scene/object/repetition. Dòng `excluded` phải ghi lý do.

Các trường số phải là số không âm; `frame_start <= frame_end`; evidence path phải tương đối với repository. Chạy validator trước khi gửi cho Triết:

```powershell
.\.venv\Scripts\python.exe scripts/validate_human_results.py `
  --manual results/manual_baseline.csv `
  --user-test results/user_test.csv
```

Validator chỉ kiểm tra contract và provenance. Nó không tính aggregate hoặc tuyên bố hiệu quả.

## Evidence tối thiểu

Mỗi measured row cần một trong các evidence đã được lưu theo policy nhóm: screen recording, timestamp log/task sheet, exported annotation hoặc observer sheet. `evidence_path` phải trỏ tới artifact tương đối; evidence lớn/raw vẫn để local và không commit vào repo. `quality_check_ref` phải trỏ tới checklist/sheet dùng để xác nhận task hoàn tất.

Kết quả thuật toán trong [`docs/track41_handoff.md`](track41_handoff.md) và [`docs/evaluation.md`](evaluation.md) là evidence riêng. Chúng không chứng minh thời gian người dùng, preference, usability hay startup dưới 3 giây.
