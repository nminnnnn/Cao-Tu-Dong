# Đánh giá (T04, T07, T11, T22)

Phụ trách: Triết. Mã nguồn: `src/evaluation/`. Ngưỡng: `configs/evaluation.json`. Lệnh chạy: `scripts/run_eval.py`.

## 1. Câu hỏi bộ chấm trả lời

> Trên một chuỗi frame, bao nhiêu phần trăm box người gán nhãn **không phải vẽ tay và không phải sửa**?

Đây là **số chủ đạo**:

```text
no_draw_no_edit_rate = n_auto_ok / n_boxes
```

- `n_boxes`: số box nhãn chuẩn (GT) của các vật thể được chấm, tính cả keyframe.
- `n_hand_drawn`: box ở frame keyframe, tính là người phải vẽ.
- `n_auto_ok`: box không phải keyframe, có dự đoán và đạt ngưỡng ở mục 3.
- `n_needs_edit` = `n_boxes − n_hand_drawn − n_auto_ok`, gồm box dự đoán lệch và box **thiếu dự đoán** (`n_missing`).

Vì keyframe nằm trong mẫu số nên tỉ lệ tối đa là `(n_boxes − n_hand_drawn) / n_boxes`. Khi mọi frame đều là keyframe (khoảng cách 0,5 s) tỉ lệ bằng 0: không tiết kiệm gì.

Luôn báo cáo ba nhóm: `all`, `stationary`, `moving`. Không dùng số gộp một mình.

## 2. Đầu vào

Tất cả là JSON, cuboid theo contract chung (`src/evaluation/cuboid.py`):

| Trường | Ghi chú |
|---|---|
| `object_id`, `frame_id` | Cặp này là khoá, trùng thì báo lỗi |
| `center_x/y/z` | mét; tâm hộp (convention nuScenes) |
| `dimension_length/width/height` | mét, phải dương |
| `yaw` | radian quanh trục z |
| `coordinate_frame` | GT và dự đoán phải cùng hệ, nếu khác thì báo lỗi |
| `source` | `manual`, `copy_box`, `ego_pose`, `interpolation` |
| `category` (tuỳ chọn) | tên nuScenes, vd `vehicle.car`, `human.pedestrian.adult` |

Ba tệp cho mỗi lần chạy:

1. `--gt`: danh sách cuboid nhãn chuẩn.
2. `--pred`: danh sách cuboid dự đoán của **một** phương pháp.
3. `--keyframes`: `{"object_id": ["frame_id", ...]}` các frame người vẽ tay.

Tuỳ chọn: `--motion` (`{"object_id": "stationary" | "moving"}`), `--frames` (thứ tự frame).

Phân loại đứng yên và di chuyển: ưu tiên truyền `--motion` từ thuộc tính nuScenes (parked, stopped, moving). Nếu không truyền, bộ chấm suy ra từ độ dịch tâm lớn nhất của GT trong hệ `global`, với ngưỡng 0,5 m (giả định, chỉnh trong config). Nếu GT không ở hệ `global` mà thiếu `--motion` thì báo lỗi.

## 3. Ngưỡng "không cần sửa"

Một box đạt khi **cả ba** điều kiện đúng:

| Mức | Tâm | Yaw | IoU 3D ô tô | IoU 3D người đi bộ, xe hai bánh |
|---|---|---|---|---|
| `strict` (mentor đề xuất) | ≤ 0,3 m | ≤ 5° | ≥ 0,7 | ≥ 0,5 |
| `loose` (**giả định của nhóm**) | ≤ 0,5 m | ≤ 10° | ≥ 0,5 | ≥ 0,3 |

- Mức `loose` do nhóm chọn để xem độ nhạy, **chưa đo trên dữ liệu**. Mentor chỉ yêu cầu báo thêm một mức lỏng hơn, không đưa con số.
- Cả hai mức đều là giả định cho đến khi đo trên dữ liệu thật (mọi con số trong báo cáo phải ghi `measured`, `assumed` hoặc `projected`).
- Nhóm "người đi bộ, xe hai bánh" xác định bằng `vulnerable_category_prefixes` trong config, gồm tên nuScenes (`human.pedestrian`, `vehicle.bicycle`, `vehicle.motorcycle`) và nuPlan/OpenScene (`pedestrian`, `bicycle`). Các loại khai báo trong `regular_category_prefixes` dùng ngưỡng ô tô. Tên không có trong hai danh sách sẽ báo lỗi; category để trống vẫn dùng ngưỡng ô tô.
- Với OpenScene, GT là nhãn tự động của nuPlan nên kết quả là "so với nhãn tự động". Dataset không có thuộc tính parked/moving, bộ chấm suy ra từ độ dịch tâm GT.

## 4. Định nghĩa các metric

| Metric | Định nghĩa |
|---|---|
| Sai số tâm | Khoảng cách Euclid 3D giữa hai tâm (m) |
| Sai số yaw | Lệch theo cung ngắn nhất, trong [0°, 180°]. Hướng ngược 180° tính là sai |
| IoU 3D | Diện tích giao của hai hình chữ nhật nhìn từ trên (hộp xoay) nhân phần chiều cao chồng nhau, chia thể tích hợp. Tự cài đặt bằng cắt đa giác lồi, không cần shapely |
| Ghost box | Có dự đoán ở frame mà GT không có box của vật đó (vật đã biến mất, bị che hoặc ra khỏi tầm quét) |
| Lệch vòng đời | `(lệch frame xuất hiện, lệch frame biến mất)` của dự đoán so với GT, đơn vị frame. Lệch biến mất dương nghĩa là dự đoán còn kéo dài sau khi vật đã hết |
| Nhất quán kích thước | Hệ số biến thiên (độ lệch chuẩn chia trung bình) lớn nhất của dài, rộng, cao trong một track dự đoán; 0 là hoàn toàn nhất quán |

Không dùng ID continuity: propagate giữ ID theo thiết kế nên chỉ số này luôn bằng 0. Thay bằng ghost box và lệch vòng đời.

## 5. Đường cong ngân sách keyframe (T22)

`keyframe_budget_curve` chạy mỗi phương pháp với khoảng cách keyframe 0,5 / 1 / 2 / 4 / 8 giây (đổi ra số frame theo `frame_period_s = 0,5`):

- Keyframe chọn cách đều từ frame đầu, **luôn thêm frame cuối**, để mọi phương pháp (kể cả nội suy cần hai đầu) dùng đúng cùng một tập keyframe.
- Phương pháp là hàm nhận các box keyframe và danh sách frame, trả về dự đoán. Hàm **không được thấy GT** của frame không phải keyframe.
- Đầu ra: một dòng cho mỗi tổ hợp phương pháp, khoảng cách, mức ngưỡng và nhóm.
- Cần đoạn đủ dài: với đoạn 6–7 sample (khoảng 3 s) các mức 4 s và 8 s chỉ còn hai keyframe đầu và cuối, đường cong không có ý nghĩa. Đoạn nên dài khoảng 20 s (40 sample).

## 6. Chạy

```bash
python scripts/run_eval.py --gt gt.json --pred pred.json --keyframes keyframes.json \
    --method C --run-id r001
python -m pytest tests -q
```

Kết quả ghi vào `results/<run-id>/<method>/`: `summary.csv`, `boxes.csv`, `ghosts.csv`, `meta.json` (phương pháp, cấu hình, git commit, thời điểm chạy). Thư mục `results/` không commit.

## 7. Giới hạn đã biết

- Đã chạy trên nuScenes mini thật theo [báo cáo kiểm chứng](nuscenes_verification.md); protocol/threshold vẫn cần nhóm review trước khi dùng làm kết quả chính thức.
- Đã [đối chiếu IoU với devkit](iou_devkit_verification.md): aligned IoU khớp trực tiếp `scale_iou`; IoU giữ nguyên tâm/yaw đối chiếu với đỉnh box devkit + Shapely trên 8.000 cặp. Devkit `scale_iou` giả định cùng tâm/hướng nên không dùng thay thế IoU hình học của repo. Chưa kiểm chứng roll/pitch.
- Chưa có thời gian thao tác: số đo thời gian là việc của T06 và T16, chỉ là số tham khảo.
- Dự đoán và GT phải cùng `coordinate_frame`; bộ chấm không tự đổi hệ toạ độ.
