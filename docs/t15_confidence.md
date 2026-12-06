# T15 — Mức tin cậy xanh/vàng/đỏ và cờ box ma

Cờ chỉ xếp thứ tự ưu tiên review. Không có cờ nào tự xoá hay tự sửa label.

## Cách gán mức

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

## Tái tạo

Cần `results/openscene` (xem [T02](../handoffs/T02.md)) và `data/openscene`. Chạy từ gốc repo, thư mục kết quả mới (khoảng 1,5 phút với 4 đoạn):

```powershell
.\.venv\Scripts\python.exe scripts/run_t15.py --input results/openscene --data data/openscene --out results/t15
```

| Đầu ra | Nội dung |
|---|---|
| `confidence.csv` | Một dòng cho mỗi box đề xuất: `clip_id, method, gap_s, frame_id, object_id, category, level, reasons, lidar_points, reference_points, nearest_keyframe_s, center_shift_m, yaw_shift_deg` |
| `level_vs_error.csv` | Kiểm chứng sau khi chạy: tỉ lệ box đạt ngưỡng chấm theo mức cờ |
| `meta.json` | Cấu hình, số box mỗi mức, commit, thời điểm |

Để ghép vào BEV (keyframe cách 4 s), chạy thêm với `--gap 4` vào thư mục riêng, xem [bàn giao T15](../handoffs/T15.md#ghép-vào-bev-openscene-t21a).

Khoá ghép với BEV: `(clip_id, method, gap_s, frame_id, object_id)`. `reasons` cách nhau bằng dấu `;`, rỗng khi xanh. `center_shift_m`, `yaw_shift_deg` là độ lệch của box đề xuất so với keyframe gần nhất.

## Kết quả trên 4 đoạn OpenScene (184.000 box đề xuất)

Gộp 4 đoạn, ô tô, ngưỡng strict. "Cờ bắt được" là tỉ lệ box không đạt ngưỡng chấm mà đã được gắn vàng hoặc đỏ.

| Keyframe mỗi | Phương pháp | Box gắn vàng/đỏ | Box không đạt | Cờ bắt được | Xanh đạt |
|---|---|---|---|---|---|
| 2 s | B ego-pose | 41% | 51% | 72% | 76% |
| 2 s | C ego-pose + nội suy | 17% | 30% | 32% | 76% |
| 4 s | B | 46% | 56% | 74% | 74% |
| 4 s | C | 28% | 46% | 48% | 66% |
| 8 s | C | 62% | 55% | 77% | 67% |

Tỉ lệ đạt giảm theo thứ tự xanh > vàng > đỏ ở gap 1, 2, 4 s với B và C, cho ô tô, người đi bộ và gộp chung (`level_vs_error.csv`). Ngoại lệ duy nhất: người đi bộ, C, 1 s (vàng 78,7% thấp hơn đỏ 86,1%). Ví dụ ô tô, C, 2 s: xanh 75,6%, vàng 43,2%, đỏ 42,1%.

## Giới hạn

- Với C, phần lớn box sai nằm ở mức xanh (cờ chỉ bắt được 32–48% ở 2–4 s). Lý do: C sai khi chuyển động thật khác nội suy, mà LiDAR trong box vẫn dày; luật hiện tại không nhìn ra lỗi này.
- Mức đỏ của C không có nghĩa là sai: ở 2 s vẫn có 42% box đỏ đạt ngưỡng. Với B, đỏ gần như chắc chắn sai (đạt ~5%).
- `fast_object` và `fast_turn` gần như không kích hoạt trên dữ liệu này (60 và 52 box trên 184.000).
- `far_from_keyframe` phản ánh khoảng cách thời gian chứ không đo lỗi; ở gap 8 s nó làm hơn một nửa box thành vàng.
- Một log, nhãn tự động nuPlan; kiểm chứng dùng chính nhãn đó.
- Ý tưởng cho vòng sau, chưa làm vì ngưỡng đã đặt trước: so tâm điểm LiDAR với tâm box để bắt box lệch dù còn nhiều điểm.
