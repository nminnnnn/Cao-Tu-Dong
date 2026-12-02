# tuat-thinh — EgoProp 3D

> **Propagate cuboids once. Review only what matters.**

Dự án N1-02B xây dựng một MVP giúp giảm thao tác lặp lại khi gán nhãn cuboid 3D cho dữ liệu autonomous driving. Từ một cuboid đã được xác nhận ở keyframe, hệ thống dùng ego-pose để dự đoán cuboid ở các frame tiếp theo, nội suy chuyển động của object giữa các keyframe, rồi đưa các frame bất thường cho annotator review.

**Thành viên**

| STT | Họ tên | MSSV | Vai trò |
|---|---|---|---|
| 1 | Nguyễn Hữu Thịnh | 2A202603308 | Dữ liệu và tọa độ |
| 2 | Đào Bình An | 2A202603264 | Nội suy chuyển động và đóng gói code |
| 3 | Nguyễn Nhật Minh | 2A202603210 | CVAT và tích hợp |
| 4 | Nguyễn Minh Triết | 2A202603279 | Đánh giá và metric |
| 5 | Đinh Hữu Thái An | 2A202603283 | User test và demo |

## Giá trị sản phẩm

CVAT là nền tảng annotation tổng quát, nhưng workflow 3D vẫn có thể yêu cầu chỉnh cuboid lặp lại qua nhiều frame. EgoProp 3D không cố thay thế CVAT hay annotator. Mục tiêu là chuyển workflow từ:

```text
chỉnh cuboid ở từng frame
```

sang:

```text
đặt keyframe → propagate → review frame rủi ro → export
```

Giá trị cần chứng minh bằng số liệu là: giảm thời gian annotation, giảm số frame phải sửa và vẫn giữ chất lượng cuboid trong ngưỡng chấp nhận được.

## MVP trong hai tuần

### Bắt buộc

- Đọc 3–5 sequence nuScenes mini đã cố định.
- Đọc LiDAR timestamp, ego-pose, calibration và annotation.
- Propagate cuboid vật đứng yên bằng ego-pose.
- Nội suy center/yaw giữa hai keyframe cho vật di chuyển.
- Giữ object ID và kích thước trong MVP.
- Export kết quả để review trong CVAT.
- So sánh manual, copy-box, ego-pose và ego-pose + interpolation.
- Đo 3D IoU, center error, yaw error, ID continuity, số frame sửa và thời gian.

### Stretch goal — chỉ làm sau khi core MVP ổn định

Review flag theo LiDAR support/chuyển động bất thường, review queue, multi-object propagation, automatic keyframe suggestion và tích hợp trực tiếp vào CVAT UI/API.

### Không làm trong MVP

Không huấn luyện detector/tracker mới, không xây lại toàn bộ CVAT, không triển khai production cloud và không cam kết tự động chính xác trong mọi trường hợp occlusion hoặc object chuyển động phức tạp.

## Pipeline

```text
1. Chọn sequence và đồng bộ LiDAR / timestamp / pose / calibration
2. Chọn keyframe và xác nhận cuboid ban đầu
3. Chuẩn hóa coordinate convention, ID, dimensions và yaw
4. Propagate vật đứng yên bằng ego-pose
5. Nội suy center/yaw cho vật di chuyển giữa các keyframe
6. Sinh review flag cho frame có rủi ro
7. Export sang format tương thích CVAT
8. Người dùng review, sửa keyframe hoặc frame bị flag
9. Đánh giá quality, thời gian và chi phí
```

## Lộ trình và phân công

Lịch dự án: **02/12/2026–13/12/2026**.

| ID | Giai đoạn | Công việc | Chính | Hỗ trợ | Hạn | Sản phẩm/tiêu chí hoàn thành |
|---|---|---|---|---|---|---|
| T01 | Nền tảng | Chọn 3–5 sequence, ghi rõ scene type | Thịnh | Thái An | 02/12 | `data/README.md`; có scene đứng yên, di chuyển, rẽ/occlusion |
| T02 | Nền tảng | Loader LiDAR, timestamp, pose, calibration, annotation | Thịnh | Bình An | 03/12 | Một command in được số frame/object |
| T03 | Nền tảng | Chốt coordinate convention và chiều transform | Thịnh | Bình An | 03/12 | `docs/coordinate_convention.md` + test thuận/nghịch |
| T04 | Nền tảng | Chốt metric, threshold, success criteria với mentor | Triết | Cả nhóm | 03/12 | `docs/evaluation.md` |
| T05 | Nền tảng | Test import/edit/export một cuboid trên CVAT | Minh | Thịnh | 04/12 | File mẫu import đúng pose, dimensions và ID |
| T06 | Nền tảng | Manual baseline: bấm giờ và đếm frame sửa | Thái An | Triết | 04/12 | `results/manual_baseline.csv` |
| T07 | Nền tảng | Copy-box baseline và evaluation runner | Triết | Thịnh | 04/12 | Baseline A chạy lại được |
| T08 | Nền tảng | Ego-pose propagation và test vật đứng yên | Thịnh | Bình An | 05/12 | Pass test đi thẳng và quay 90° |
| T09 | Nội suy | Nội suy center/yaw giữa hai keyframe | Bình An | Thịnh | 07/12 | Xử lý đúng wrap-around ±180° |
| T10 | Nội suy | Chạy nhiều sequence, log lỗi tọa độ | Thịnh | Bình An | 08/12 | `results/propagation_log.csv` |
| T11 | Nội suy | 3D IoU, center/yaw error, ID continuity, correction rate | Triết| Bình An | 08/12 | Báo cáo tách vật đứng yên/di chuyển |
| T12 | Nội suy | Adapter export cuboid sang CVAT | Minh | Thịnh | 08/12 | Output review được trong CVAT |
| T13 | Tích hợp | Keyframe → propagate → export → review → sửa → export | Minh | Cả nhóm | 10/12 | Một sequence chạy end-to-end |
| T14 | Tích hợp | Quy tắc thêm keyframe khi xe rẽ/đổi tốc độ | Bình An | Triết | 10/12 | `docs/keyframe_policy.md` |
| T15 | Tích hợp | Flag ít điểm LiDAR/chuyển động bất thường | Triết | Minh | 10/12 | Flag chỉ ưu tiên review, không tự xóa label |
| T16 | Demo | User test manual vs tool | Thái An | Triết | 11/12 | `results/user_test.csv` |
| T17 | Demo | Tổng hợp kết quả, failure analysis, business impact | Triết | Cả nhóm | 12/12 | Charts + business summary có nguồn số liệu |
| T18 | Demo | Slide, video demo, fallback offline | Thái An | Minh | 13/12 | Demo không cần internet |
| T19 | Demo | Đóng gói code, README, requirements, reproduce check | Bình An | Thịnh | 13/12 | Teammate khác chạy được theo README |

### Milestone

- **M1 — 03/12:** Data contract frozen: timestamp, frame convention, transform direction.
- **M2 — 05/12:** Manual, copy-box và ego-pose baseline chạy được.
- **M3 — 08/12:** Interpolation và metrics chạy trên nhiều sequence.
- **M4 — 10/12:** End-to-end review/import/export chạy được.
- **M5 — 12/12:** Có benchmark, failure analysis và business impact.
- **M6 — 13/12:** Demo offline, video backup, slide và README hoàn tất.

## Phân chia job theo hướng mentor mới

Mục tiêu chung: **“Vẽ một lần, duyệt theo ngoại lệ”**. Mỗi phần phải ghép được vào cùng một JSON contract, dùng cùng sequence/object ID/keyframe và ghi rõ số liệu là `measured`, `assumed` hay `projected`.

| Owner | Phạm vi chính | Deliverable bắt buộc | Phối hợp |
|---|---|---|---|
| **Thịnh — Dữ liệu & tọa độ** | Chốt frame convention; loader nuScenes; kiểm tra timestamp, calibration, ego-pose; test xe đỗ và round-trip transform | `docs/coordinate_convention.md`; `src/propagation/geometry.py`; loader đọc được 5 scene trong `data/README.md`; test identity/inverse/đi thẳng/quay 90°; log điểm trong box | Bình An thống nhất schema và phép biến đổi; Triết dùng output để chấm |
| **Bình An — Propagation & interpolation** | Làm A copy-box, baseline nội suy không bù ego, B ego-pose, C ego-pose + interpolation; khóa dimensions theo track; cập nhật cả track khi sửa keyframe | `src/propagation/`; test yaw wrap ±180°, endpoint, moving/stationary; bảng so sánh A/B/C/baseline; xử lý gaps 0.5/1/2/4/8 s | Thịnh chốt tọa độ; Triết chốt input/output metric |
| **Nhật Minh — CVAT & BEV demo** | Thử import/edit/export một cuboid trước; làm màn hình BEV canvas offline nếu CVAT không đạt; timeline/confidence strip; bật tắt A/B/C/GT; kéo thả sửa box | `src/cvat/`; `demo/` hoặc `scripts/demo`; fixture round-trip CVAT hoặc fallback JSON; demo mở dưới 3 giây, không cần mạng | Thịnh cung cấp scene/point cloud; Bình An cung cấp prediction; Thái An kiểm thử thao tác |
| **Minh Triết — Metrics & benchmark** | Viết bộ chấm tự động từ ngày đầu; primary metric là tỉ lệ box không cần vẽ/sửa; 3D IoU, center/yaw error, dimension consistency, ghost-box; tách stationary/moving | `src/evaluation/`; `docs/evaluation.md`; keyframe-budget curve theo 0.5/1/2/4/8 s; bảng A/B/C/baseline; không dùng ID continuity làm metric chính | Thịnh cung cấp GT; Bình An cung cấp các method; số liệu phải có file kết quả |
| **Thái An — User test & demo story** | Thiết kế protocol manual vs tool; đo chéo thời gian/thao tác; chọn 3 cảnh demo xe đỗ/xe chạy/khúc cua; chuẩn bị slide, video fallback và thông điệp sản phẩm | `results/manual_baseline.csv`, `results/user_test.csv`; kịch bản demo dưới 3 phút; bảng vẽ tay/sửa/máy đề xuất; slide roadmap 4 giai đoạn | Minh phụ trách UI; Triết cung cấp số liệu; cả nhóm rehearsal |

### Quy tắc ghép việc hằng ngày

1. **Một JSON contract dùng chung ngay từ ngày đầu:** `object_id`, `frame_id`, `timestamp`, center, dimensions, yaw, coordinate frame, source, lifecycle, point count và confidence/review flag khi có.
2. **Mọi method chạy trên cùng input:** cùng scene, object ID, frame range và keyframe; không đổi threshold sau khi xem kết quả mà không ghi lại.
3. **Đánh giá theo hai nhóm:** luôn tách vật đứng yên và vật di chuyển; thêm cảnh báo box ma khi point count thấp hoặc vật biến mất/occlusion.
4. **CVAT phải được kiểm chứng sớm:** nếu import/edit/export không qua fixture thì chốt fallback BEV, không dồn rủi ro tới cuối dự án.
5. **Mỗi ngày ghép một lát cắt dọc:** loader → propagation → evaluation → export/demo; không chờ từng module hoàn thiện riêng.
6. **Mốc đóng băng:** cuối 11/12 chỉ sửa lỗi; không thêm feature mới. Point-cloud refinement là giai đoạn 3, detector/keyframe suggestion là giai đoạn 4 sau pilot.

### Roadmap kỹ thuật 4 giai đoạn

1. **Hình học:** ego-pose đúng, dimensions khóa theo track, stationary object chỉ vẽ một lần.
2. **Chuyển động:** interpolation, constant-velocity extrapolation, mô hình rẽ khi đủ dữ liệu.
3. **Bám điểm:** tinh chỉnh center/yaw/ground height theo point cloud để chịu ego-pose nhiễu.
4. **Model:** detector 3D pretrained và gợi ý nơi cần thêm keyframe sau pilot.

Mỗi owner gửi cuối ngày: `Done`, `Evidence`, `Blocked`, `Next`. Không commit raw data, credential, video lớn hoặc số liệu benchmark không có file chứng minh.

---

## Technical contract

Transformation vật đứng yên phải đi theo chuỗi:

```text
LiDAR(t) → ego(t) → global → ego(t+1) → LiDAR(t+1)
```

Tên hàm phải thể hiện frame nguồn/đích. Ví dụ:

```python
p_global = T_global_ego @ T_ego_lidar @ p_lidar
p_lidar_next = T_lidar_ego_next @ T_ego_global_next @ p_global
```

Phải xác nhận chiều matrix theo convention của nuScenes và library đang dùng; không đoán chiều từ tên biến. Cuboid tối thiểu gồm `object_id`, `frame_id`, `timestamp`, center, dimensions, yaw, `coordinate_frame` và `source`.

## Evaluation

Dùng cùng sequence, object ID, frame range và keyframe ban đầu cho mọi method.

| Method | Ý nghĩa |
|---|---|
| A — Copy box | Copy cuboid trước đó, không bù chuyển động |
| Baseline — Interpolation không bù ego | Nội suy trong hệ cảm biến, dùng để so với cách mặc định của tool |
| B — Ego-pose | Bù chuyển động của ego-vehicle |
| C — Ego-pose + interpolation | Bù ego-pose và nội suy object motion |
| Manual | Reference theo protocol cố định |

Báo cáo chính là tỉ lệ box không phải vẽ và không phải sửa. Báo cáo phụ gồm 3D IoU, center error, yaw error, dimension consistency, ghost-box count và time/object; luôn tách stationary/moving. Keyframe budget phải chạy ở 0,5 / 1 / 2 / 4 / 8 giây. Ngưỡng đề xuất `center ≤ 0,3 m`, `yaw ≤ 5°`, IoU `≥ 0,7` cho ô tô và `≥ 0,5` cho pedestrian/bike chỉ được gọi là giả định cho tới khi đo trên dữ liệu.

## Cấu trúc repo

```text
tuat-thinh/
├── README.md
├── RULES.md
├── configs/              # Cấu hình sequence và thí nghiệm
├── data/                 # Dataset local; không commit raw data
├── docs/                 # Coordinate, evaluation, keyframe policy
├── results/              # Kết quả local; không commit output lớn
├── scripts/              # Entry points chạy pipeline
├── src/
│   ├── propagation/      # Copy box, ego-pose, interpolation
│   ├── cvat/             # Import/export adapter
│   └── evaluation/       # Metrics và benchmark
└── tests/                # Geometry, interpolation, integration tests
```

## Chạy và demo

Demo nên dưới 3 phút: chạy copy-box để cho thấy drift, chạy ego-pose cho object đứng yên, chạy interpolation cho object di chuyển, mở output trong CVAT, rồi hiển thị time saved và edited frames. Luôn có video/screenshot fallback và chạy được offline.

## Business case

```text
saved_hours = objects × frames × seconds_saved_per_frame / 3600
labor_value_saved = saved_hours × annotation_cost_per_hour
```

Mọi con số phải ghi rõ là `measured`, `assumed` hoặc `projected`. Thông điệp chính:

> EgoProp 3D giữ con người trong vòng lặp ở frame khó, nhưng loại bỏ chỉnh sửa lặp lại ở frame dễ — biến annotation từ workflow per-frame thành workflow keyframe-and-review.

## Quy tắc làm việc

Các quy tắc chi tiết về code, Git, dữ liệu, thử nghiệm, AI/vibe coding, review và definition of done nằm ở [`RULES.md`](RULES.md).
