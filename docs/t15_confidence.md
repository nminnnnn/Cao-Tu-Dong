# T15 — Mức tin cậy xanh/vàng/đỏ và cờ box ma

Cờ chỉ xếp thứ tự ưu tiên review. Không có cờ nào tự xoá hay tự sửa label.

**Phiên bản hiện tại: v2 (08/12)**, `configs/confidence_v2.json`, là mặc định của `run_t15.py`. Bản v1 (06/12, `configs/confidence.json`) giữ nguyên để tái tạo; mô tả v1 ở [phần cuối](#v1-0612).

## v2 — kiểm tra vị trí box

v1 chỉ đếm điểm LiDAR trong box, nên box trượt nửa thân xe mà vẫn ôm mặt xe dày điểm vẫn báo xanh. Với C, ô tô, keyframe cách 4 s, v1 để 33,8% box xanh là box sai. v2 giữ nguyên các luật đếm điểm của v1 và thêm hai kiểm tra vị trí:

| Lý do | Cách tính (không dùng GT) | Mức |
|---|---|---|
| `point_misfit` | Lấy điểm của vật trong box keyframe gần nhất (bỏ 0,3 m sát đáy để loại mặt đường), căn vào điểm quanh box đề xuất (nới 1,5 m) bằng ICP 2D. Độ dịch cần để khớp là ước lượng box lệch bao nhiêu. Chỉ tính khi hai bên đều có ≥ 20 điểm. | dịch > 0,3 m hoặc xoay > 5°: vàng; dịch > 1,0 m: đỏ |
| `motion_mismatch` | So box đề xuất với các chuyển động mà keyframe cho phép: đường thẳng qua cặp keyframe bao quanh, qua cặp trước và cặp sau (ngoại suy vận tốc không đổi). Đo trên BEV. | lệch > 0,3 m hoặc > 5°: vàng |
| `far_from_keyframe` | Bỏ trong v2: luật này đo thời gian, không đo lỗi, và làm hơn nửa box thành vàng ở gap 8 s. | — |

Ngưỡng vàng 0,3 m và 5° lấy đúng ngưỡng chấm strict (`configs/evaluation.json`); đỏ 1,0 m bằng hai lần ngưỡng loose. Tất cả được ghi vào `configs/confidence_v2.json` ngày 08/12 trước khi chạy v2 trên dữ liệu thật, và không chỉnh sau khi xem kết quả.

`point_misfit` còn cho **gợi ý sửa**: `fit_dx_m`, `fit_dy_m` (m, trong hệ của box đề xuất: x theo hướng đầu xe, y sang trái) và `fit_dyaw_deg`. Áp gợi ý = dịch tâm box một đoạn (dx, dy) theo hệ box rồi xoay thêm dyaw (`apply_fit`). Gợi ý chỉ để người review tham khảo, không tự áp.

## Metric đánh giá cảnh báo (nhóm 2)

Một box "sai" khi không đạt ngưỡng chấm so với GT. GT chỉ dùng sau khi đã gán mức. Coi cờ như hàng đợi review: người review kiểm tra mọi box vàng/đỏ và tin mọi box xanh.

| Metric | Cột trong `review_metrics.csv` | Cách tính |
|---|---|---|
| Phải review | `review_pct` | box vàng/đỏ / tổng box |
| Pass nhầm | `false_green_pct` | box xanh mà sai / box xanh |
| Bắt lỗi | `catch_pct` | box sai được báo vàng/đỏ / box sai |
| Độ chính xác cờ | `flag_precision_pct` | box vàng/đỏ thật sự sai / box vàng/đỏ |
| Lỗi còn sót | `residual_error_pct` | box xanh mà sai / tổng box; so với `error_rate_pct` (không review gì) |
| Lift | `lift` | bắt lỗi / phải review; lớn hơn 1 là tốt hơn review ngẫu nhiên |
| Gợi ý sửa đúng | `fix_success_pct` | trong box sai có `point_misfit`, tỉ lệ đạt ngưỡng sau khi áp gợi ý |
| Gợi ý làm hỏng | `fix_breaks_pct` | trong box đúng có `point_misfit`, tỉ lệ hết đạt sau khi áp gợi ý |

`reason_metrics.csv` cho từng lý do: số box gắn, độ chính xác, phần trăm box sai mang lý do đó, số box sai chỉ lý do đó bắt được. Có thêm bảng tách theo đoạn (`review_metrics_by_clip.csv`) và theo vật đứng yên/di chuyển (`review_metrics_by_motion.csv`).

## Kết quả v2 trên 4 đoạn OpenScene (183.928 box đề xuất)

C (ego-pose + nội suy), ô tô, ngưỡng strict. Mỗi ô ghi v1 → v2.

| Keyframe mỗi | Box sai nếu không review | Phải review | Pass nhầm | Bắt lỗi | Lỗi còn sót |
|---|---|---|---|---|---|
| 1 s | 7,4% | 12,5 → 44,0% | 5,5 → 1,7% | 34,9 → 87,2% | 4,8 → 0,9% |
| 2 s | 29,9% | 16,9 → 55,3% | 24,4 → 3,0% | 32,3 → 95,5% | 20,2 → 1,4% |
| 4 s | 46,2% | 28,2 → 62,8% | 33,8 → 6,6% | 47,5 → 94,7% | 24,3 → 2,5% |
| 8 s | 55,1% | 61,7 → 70,7% | 33,1 → 14,2% | 77,0 → 92,5% | 12,7 → 4,2% |

- B, ô tô, 4 s: bắt lỗi 74,3 → 96,9%, pass nhầm 26,4 → 5,3%, phải review 45,8 → 67,9%.
- Người đi bộ, C, 4 s: bắt lỗi 40,3 → 92,5%, nhưng phải review 31,3 → 82,7% và pass nhầm vẫn 15,1%.
- Theo từng đoạn (C, ô tô, 2 s và 4 s), bắt lỗi của v2 nằm trong khoảng 90,4–98,5% ở cả 4 đoạn, nên kết quả không đến từ riêng một đoạn.
- Độ chính xác từng lý do (C, ô tô, 4 s): `point_misfit` 92,4% (gắn trên 55,6% box sai), `motion_mismatch` 74,8% (gắn trên 89,3% box sai). Ở 1 s, `motion_mismatch` chỉ chính xác 15,6%.
- Gợi ý sửa (C, ô tô, strict): ở 2 s, 70,9% box sai có `point_misfit` đạt ngưỡng sau khi áp gợi ý; ở 4 s là 36,4%. Áp gợi ý cho box đúng thì làm hỏng 67–86% số đó, nên không được tự áp.

Thử thêm sau khi đã có kết quả (chỉ để hiểu, **không** dùng để chọn ngưỡng), C, ô tô, 4 s: v1 với ngưỡng tỉ lệ điểm 70% bắt lỗi 58,8%, phải review 36,1%; v2 bỏ `motion_mismatch` bắt 77,1%, review 43,0%; v2 bỏ `point_misfit` bắt 93,7%, review 61,5%. Bảng đủ: [review_metrics_v1_vs_v2.csv](../handoffs/T15/review_metrics_v1_vs_v2.csv), cột `config`.

## Giới hạn v2

- Bắt lỗi tăng mạnh nhưng phải review nhiều hơn. Ở 1 s phải review 44% trong khi chỉ 7,4% box sai: `motion_mismatch` báo nhầm nhiều khi keyframe gần nhau, vì sai số nhãn keyframe bị phóng đại khi ngoại suy. Hướng sửa (chưa làm, cần dữ liệu khác để kiểm chứng): nới ngưỡng theo khoảng ngoại suy.
- Vật đứng yên: 0–0,3% box sai nhưng vẫn phải review 12–14% (do luật đếm điểm của v1).
- `point_misfit` cần ≥ 20 điểm mỗi bên: có ở khoảng 71–75% box ô tô của C, ít hơn nhiều với người đi bộ.
- Một log, nhãn tự động nuPlan; kiểm chứng dùng chính nhãn đó. Ngưỡng v2 đặt trước khi chạy, nhưng mới đo trên đúng 4 đoạn này.
- Chạy lâu hơn v1 vì có ICP: trên máy ảo Linux 4 nhân, khoảng 45 s cho một đoạn ở một gap.

## Tái tạo

Cần `results/openscene` (xem [T02](../handoffs/T02.md)) và `data/openscene`. Chạy từ gốc repo, thư mục kết quả mới:

```powershell
.\.venv\Scripts\python.exe scripts/run_t15.py --input results/openscene --data data/openscene --out results/t15v2
```

So v1 và v2 trên cùng các box mà không đọc lại LiDAR (gán lại mức từ tín hiệu đã lưu):

```powershell
.\.venv\Scripts\python.exe scripts/t15_review_metrics.py --run results/t15v2 --config configs/confidence.json --out results/t15v2-as-v1
```

Kết quả 08/12 được chạy tách theo đoạn và gap (`--clip <đoạn> --gap 1 2`, rồi `--gap 4 8`) vì máy ảo giới hạn 180 s mỗi lệnh, sau đó gộp `confidence.csv` và `box_outcome.csv`. Phép kiểm tra: gán lại mức bằng config v1 từ tín hiệu của lần chạy v2 cho kết quả trùng hoàn toàn với lần chạy v1 ngày 06/12 (0 khác biệt trên 183.928 box).

| Đầu ra | Nội dung |
|---|---|
| `confidence.csv` | Một dòng cho mỗi box đề xuất. Các cột v1, thêm tín hiệu thô: `nearest_keyframe_s_raw, implied_speed_mps, implied_yaw_rate_deg_s, fit_points_template, fit_points_scene, fit_dx_m, fit_dy_m, fit_shift_m, fit_dyaw_deg, fit_inlier_fraction, motion_disagreement_m, motion_disagreement_deg`. Không chứa GT. |
| `box_outcome.csv` | Kết quả chấm theo GT cho từng box: sai số, `ok_strict/ok_loose`, `fix_ok_strict/fix_ok_loose` (sau khi áp gợi ý). Tách riêng để BEV không đọc nhầm GT. |
| `review_metrics*.csv`, `reason_metrics.csv` | Metric nhóm 2 ở trên |
| `level_vs_error.csv` | Như v1: tỉ lệ đạt theo mức |
| `meta.json` | Cấu hình, số box mỗi mức, commit, thời điểm |

Khoá ghép với BEV: `(clip_id, method, gap_s, frame_id, object_id)`. `reasons` cách nhau bằng dấu `;`, rỗng khi xanh. `center_shift_m`, `yaw_shift_deg` là độ lệch của box đề xuất so với keyframe gần nhất.

# v1 (06/12)

### Cách gán mức

Mỗi box do máy đề xuất (không gồm keyframe vẽ tay) nhận một mức và danh sách lý do. Mức là mức xấu nhất trong các lý do; không có lý do thì là xanh.
Chỉ dùng điểm LiDAR, keyframe và ego-pose. Không dùng GT của các frame giữa.

| Lý do | Điều kiện | Mức |
|---|---|---|
| `ghost_suspect` | 0 điểm LiDAR trong box | đỏ |
| `low_lidar_points` | 1–4 điểm | vàng |
| `lidar_drop` | số điểm / số điểm ở keyframe gần nhất < 0,2 (đỏ) hoặc < 0,5 (vàng); chỉ xét khi keyframe có ≥ 10 điểm và box còn điểm | đỏ / vàng |
| `fast_object` | tốc độ ngầm giữa hai keyframe quanh box vượt 35 m/s (xe), 4 m/s (người đi bộ), 15 m/s (xe hai bánh) | vàng |
| `fast_turn` | tốc độ quay giữa hai keyframe vượt 90°/s | vàng |
| `far_from_keyframe` | keyframe gần nhất cách ≥ 2 s | vàng |

Ngưỡng nằm trong `configs/confidence.json`, đặt ngày 06/12 trước khi chạy trên dữ liệu thật và không chỉnh sau khi xem kết quả (RULES.md).
`ghost_suspect` là nghi ngờ, không phải kết luận: nhãn nuPlan thật cũng có box không có điểm LiDAR nào (1.037 trên 16.514 box).

### Tái tạo

Cần `results/openscene` (xem [T02](../handoffs/T02.md)) và `data/openscene`. Chạy từ gốc repo, thư mục kết quả mới (khoảng 1,5 phút với 4 đoạn, trước khi có v2). Từ 08/12 phải ghi rõ config v1, vì mặc định đã là v2:

```powershell
.\.venv\Scripts\python.exe scripts/run_t15.py --input results/openscene --data data/openscene --config configs/confidence.json --out results/t15
```

| Đầu ra | Nội dung |
|---|---|
| `confidence.csv` | Một dòng cho mỗi box đề xuất: `clip_id, method, gap_s, frame_id, object_id, category, level, reasons, lidar_points, reference_points, nearest_keyframe_s, center_shift_m, yaw_shift_deg` |
| `level_vs_error.csv` | Kiểm chứng sau khi chạy: tỉ lệ box đạt ngưỡng chấm theo mức cờ |
| `meta.json` | Cấu hình, số box mỗi mức, commit, thời điểm |

Để ghép vào BEV (keyframe cách 4 s), xem [bàn giao T15](../handoffs/T15.md#ghép-vào-bev-openscene-t21a).

Khoá ghép với BEV: `(clip_id, method, gap_s, frame_id, object_id)`. `reasons` cách nhau bằng dấu `;`, rỗng khi xanh. `center_shift_m`, `yaw_shift_deg` là độ lệch của box đề xuất so với keyframe gần nhất.

### Kết quả trên 4 đoạn OpenScene (184.000 box đề xuất)

Gộp 4 đoạn, ô tô, ngưỡng strict. "Cờ bắt được" là tỉ lệ box không đạt ngưỡng chấm mà đã được gắn vàng hoặc đỏ.

| Keyframe mỗi | Phương pháp | Box gắn vàng/đỏ | Box không đạt | Cờ bắt được | Xanh đạt |
|---|---|---|---|---|---|
| 2 s | B ego-pose | 41% | 51% | 72% | 76% |
| 2 s | C ego-pose + nội suy | 17% | 30% | 32% | 76% |
| 4 s | B | 46% | 56% | 74% | 74% |
| 4 s | C | 28% | 46% | 48% | 66% |
| 8 s | C | 62% | 55% | 77% | 67% |

Tỉ lệ đạt giảm theo thứ tự xanh > vàng > đỏ ở gap 1, 2, 4 s với B và C, cho ô tô, người đi bộ và gộp chung (`level_vs_error.csv`). Ngoại lệ duy nhất: người đi bộ, C, 1 s (vàng 78,7% thấp hơn đỏ 86,1%). Ví dụ ô tô, C, 2 s: xanh 75,6%, vàng 43,2%, đỏ 42,1%.

### Giới hạn

- Với C, phần lớn box sai nằm ở mức xanh (cờ chỉ bắt được 32–48% ở 2–4 s). Lý do: C sai khi chuyển động thật khác nội suy, mà LiDAR trong box vẫn dày; luật hiện tại không nhìn ra lỗi này.
- Mức đỏ của C không có nghĩa là sai: ở 2 s vẫn có 42% box đỏ đạt ngưỡng. Với B, đỏ gần như chắc chắn sai (đạt ~5%).
- `fast_object` và `fast_turn` gần như không kích hoạt trên dữ liệu này (60 và 52 box trên 184.000).
- `far_from_keyframe` phản ánh khoảng cách thời gian chứ không đo lỗi; ở gap 8 s nó làm hơn một nửa box thành vàng.
- Một log, nhãn tự động nuPlan; kiểm chứng dùng chính nhãn đó.
- Ý tưởng cho vòng sau, chưa làm vì ngưỡng đã đặt trước: so tâm điểm LiDAR với tâm box để bắt box lệch dù còn nhiều điểm.
