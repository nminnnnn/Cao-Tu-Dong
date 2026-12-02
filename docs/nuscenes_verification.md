# Kiểm chứng phần Bình An trên nuScenes mini — 03/12/2026

Kết quả **measured** bằng annotation thật của `nuScenes v1.0-mini`, kênh `LIDAR_TOP`, trên nhánh `binhan`. Đây là kiểm chứng propagation và metric, chưa phải user test đo thời gian annotation hoặc kiểm chứng CVAT/BEV.

## Phạm vi và tái tạo

Dataset local ở `data/nuscenes`, gồm metadata và point cloud. Chạy từ gốc repo, Python 3.12 và `requirements.txt`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -u scripts/verify_nuscenes.py --data data/nuscenes --scenes scene-0655 scene-0796 scene-0103 scene-0061 scene-0553 --out results/binhan-nuscenes-20261203-v2
```

Chọn tên output mới khi chạy lại; script không ghi đè run đã có. Lượt `results/binhan-nuscenes-20261203` là lượt chẩn đoán trước khi sửa dense reference; dùng **`-v2`** cho báo cáo cuối.

| Scene | Sample | Track trong scene | Box GT |
|---|---:|---:|---:|
| scene-0655 | 41 | 140 | 2.373 |
| scene-0796 | 40 | 51 | 716 |
| scene-0103 | 40 | 123 | 2.090 |
| scene-0061 | 39 | 227 | 4.699 |
| scene-0553 | 41 | 57 | 1.991 |
| Tổng | 201 | 598 | 11.869 |

Mỗi scene dùng toàn bộ sample từ đầu đến cuối và mọi annotation, không chỉ các vật thể minh họa trong `data/README.md`. 598 là tổng track theo scene, không phải số instance đã khử trùng trên cả dataset. Sample token đầu/cuối và thời lượng thực được lưu trong `scenes.csv`.

## Kiểm tra đã thực hiện

- 55 test đạt, gồm test gốc và test hồi quy cho timestamp LiDAR không đều/trôi khỏi lưới 2 Hz.
- Đọc đủ 201 file point cloud của các sample đã chọn; kiểm tra mảng điểm hữu hạn.
- Đối chiếu ma trận LiDAR → global với phép ghép của devkit ở từng frame. Đối chiếu tâm và dimensions của 11.869 annotation bằng đường biến đổi box của devkit; dung sai tâm `1e-8` m.
- Kiểm tra endpoint center/yaw, timestamp và dimensions khóa theo keyframe đầu trên prediction của cả 4 method, cả 5 gap. Tổng 237.380 box prediction được kiểm tra.
- Đối chiếu IoU dạng yaw-only bằng phép giao polygon của Shapely cho các cặp prediction/GT không phải keyframe, lấy mẫu đều theo thứ tự output (tối đa 100 cặp mỗi method/gap/scene). Dung sai `1e-7`; kết quả chi tiết trong `scenes.csv`. Shapely là phép cắt polygon độc lập, còn dimensions/yaw/height theo cùng contract của repo; đây không phải kiểm chứng IoU cho cuboid có roll/pitch.
- Lượt cuối đối chiếu 8.000 cặp IoU; sai lệch lớn nhất so với phép giao Shapely là `1,963e-8`, nằm trong dung sai. SHA-256 các file source/config đã được đối chiếu lại và khớp code cuối đang có.
- Các method chỉ nhận box ở keyframe cùng pose/timestamp. GT của frame giữa chỉ dùng để chấm.

## Kết quả chất lượng

Ngưỡng giữ nguyên `configs/evaluation.json`: strict có tâm ≤ 0,3 m, yaw ≤ 5°, IoU ≥ 0,7 cho nhóm mặc định và ≥ 0,5 cho pedestrian/bike. Đây vẫn là **ngưỡng giả định theo protocol**, chưa hiệu chuẩn bằng user test.

Bảng là tỷ lệ `n_auto_ok / n_boxes`, **đã tính cả keyframe phải vẽ tay trong mẫu số**, cộng số đếm các scene rồi chia; không lấy trung bình tỷ lệ từng scene.

| Gap mục tiêu | A copy-box | Baseline LiDAR | B ego-pose | C global interpolation |
|---|---:|---:|---:|---:|
| 0,5 s | 0% | 0% | 0% | 0% |
| 1 s | 5,05% | 29,36% | 30,85% | 44,89% |
| 2 s | 7,41% | 24,93% | 42,44% | 63,64% |
| 4 s | 8,59% | 17,61% | 43,75% | 64,88% |
| 8 s | 8,96% | 13,73% | 38,07% | 57,55% |

Tại 2 s có 3.619 keyframe/11.869 box GT. C có 7.553 box tự sinh đạt và 697 box không phải keyframe cần sửa. Sai số trung bình của các box tự sinh của C: tâm 0,0771 m, yaw 0,3858°, IoU 0,8906.

Tách stationary/moving ở 2 s, strict:

| Nhóm | Box GT | A | Baseline | B | C |
|---|---:|---:|---:|---:|---:|
| Stationary | 4.372 | 18,30% | 30,90% | 61,21% | 65,60% |
| Moving | 7.497 | 1,07% | 21,45% | 31,49% | 62,49% |

Phân nhóm sử dụng quy tắc sẵn có của evaluator: độ dịch tâm lớn nhất trong global ≤ 0,5 m thì stationary. Chưa thay thế bằng thuộc tính parked/stopped/moving của nuScenes.

## Sửa lỗi được phát hiện nhờ dữ liệu thật

Khoảng LiDAR giữa hai sample thực nằm trong khoảng xấp xỉ 0,399–0,600 s trên các scene này. Sampler cũ chỉ thêm keyframe sau khi thời gian đã trôi qua ≥ gap, nên có thể bỏ sample 0,499 s và làm lệch budget.

CLI hiện chọn annotation gần nhất với lưới thời gian neo tại keyframe đầu, thêm keyframe cuối. Riêng gap ≤ `frame_period_s` (0,5 s) dùng toàn bộ annotation theo định nghĩa dense/manual reference. Vì vậy 0,5 s không được báo là tiết kiệm thao tác. Cả bốn method dùng cùng tập keyframe ở từng gap. Không thay đổi threshold chất lượng sau khi xem kết quả.

## Failure analysis và giới hạn

- C vẫn là nội suy tuyến tính, không bảo đảm đúng khi vật tăng tốc/rẽ giữa keyframe. Tại `scene-0655`, C gap 8 s có vật moving lệch tâm tới khoảng 5,795 m; tăng khoảng keyframe không phải lúc nào cũng tốt. Có thể truy lại object `fa115db15dad4442888c958983899bcf` trong `gap-8s/details_C.json`.
- Dimensions khóa theo keyframe đầu của mỗi track, kể cả khi các keyframe GT sau có kích thước khác. Endpoint center/yaw đúng không có nghĩa toàn bộ cuboid trùng GT nếu dimensions thay đổi.
- Toàn bộ annotation gồm nhiều category, không chỉ xe. Quy tắc ngưỡng category giữ nguyên evaluator hiện có.
- Benchmark biết keyframe đầu/cuối từ GT. Không dùng kết quả này để tuyên bố tự phát hiện thời điểm xuất hiện/biến mất hoặc detector/tracker. Ghost thấp/không có trong run này không chứng minh tính năng tự xử lý occlusion.
- Chưa review trực quan trong CVAT/BEV, chưa đo số giây tiết kiệm, confidence, thao tác sửa hoặc chất lượng trên dataset khác. Chưa kiểm chứng pipeline cuối của cả nhóm.
- Adapter `evaluation_methods` cho budget runner cũ vẫn thừa hưởng sampler theo số frame/annotation của runner đó. Dùng CLI `run_propagation.py --benchmark` hoặc script kiểm chứng này để có policy timestamp mới.

## Đầu ra cho người nhận

- `results/binhan-nuscenes-20261203-v2/<scene>/manifest.json`: frame ID, LiDAR path, timestamp, transform.
- `.../<scene>/scene_gt.json`: annotation global dùng chấm.
- `.../<scene>/benchmark/gap-2s/`: box keyframe, mapping keyframe, prediction A/baseline/B/C và chi tiết chấm.
- `.../aggregate.csv`: tổng hợp box-weighted, đủ strict/loose và stationary/moving.
- `.../per_scene_summary.csv`, `scenes.csv`, `verification.json`: báo cáo từng scene, các phép kiểm tra, git commit và SHA-256 source/config để xác định code đang chạy dù chưa commit.
- Bản aggregate và danh sách scene nhỏ có thể chia sẻ nằm ở [handoffs/T09/nuscenes](../handoffs/T09/nuscenes/). Raw data và prediction đầy đủ giữ local trong `results/`, lấy lại bằng lệnh trên.

Minh dùng frame/object ID ghép prediction global với manifest trước khi đưa lên BEV/CVAT. Triết dùng số đếm và config gốc để review protocol; Thịnh dùng manifest/scene ranges để tái tạo việc ghép loader và propagation.
