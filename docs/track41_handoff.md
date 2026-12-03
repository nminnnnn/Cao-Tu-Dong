# Bàn giao prediction cho demo 41 frame — 03/12/2026

Owner: Bình An. Đầu vào là [T02](../handoffs/T02.md) mới của Thịnh, scene-0655 sample 0–40, object `f15b074ac8ec45f290fc945a9b16ed0d`. Minh nhận prediction để review/CVAT; Triết nhận kết quả chấm. Core interpolation vẫn trong `src/propagation/methods.py`; phần này nối output nhiều keyframe với adapter BEV/CVAT hiện có.

## Chạy lại

Từ gốc repo, Python 3.12, dependencies theo `requirements.txt` và dataset nuScenes v1.0-mini tại `data/nuscenes`:

```powershell
.\.venv\Scripts\python.exe scripts/run_scene_demo.py --data data/nuscenes --scene scene-0655 --object f15b074ac8ec45f290fc945a9b16ed0d --start 0 --end 40 --out results/t01-scene-0655
.\.venv\Scripts\python.exe scripts/run_track_demo.py --run results/t01-scene-0655 --data data/nuscenes --gap 2 --out results/binhan-track41-final
```

Nếu output đã có thì dùng tên run mới. Lệnh thứ hai giữ nguyên dữ liệu T02, không ghi đè prediction cũ. Gap 2 s chỉ là điểm demo trong bộ gap đã định trước, không phải ngưỡng tự tối ưu sau khi xem kết quả.

`--gap` dùng annotation GT tại các keyframe để mô phỏng box đã xác nhận cho benchmark/demo. Không gọi đây là annotation hoàn toàn tự động hoặc số đo thời gian tiết kiệm.

## File nào là trang BEV

- `demo/bev.html`: **template** được quản lý trong Git, có placeholder `__BEV_DATA__`. Nếu mở trực tiếp, trang hiện màn hình chọn file; dùng nút **Chọn file demo HTML** để nạp bản đã có dữ liệu trong `results/`, thay vì canvas trống.
- `results/binhan-track41-final/bev.html`: bản đã nhúng point cloud/box của đủ 41 frame, mở bằng Edge/Chrome và dùng offline. A màu cam, B xanh dương, baseline tím, C xanh ngọc, GT vàng nhạt nét đứt. Mặc định cận cảnh vật, bật C + GT để dễ đối chiếu; chọn **Tất cả** hoặc bật/tắt lớp ở bảng bên trái. Đây là viewer, chưa có kéo thả chỉnh cuboid.
- Điểm màu hồng và lịch sử màu tím vẫn dựa trên GT như demo của Minh, không phải điểm được thuật toán C tự tích lũy hoặc input của bộ chấm.

## Output và hợp đồng dữ liệu

| Đầu ra trong thư mục run | Nội dung |
|---|---|
| `keyframe_boxes.json` | Danh sách cuboid keyframe đầy đủ, global, mét/radian, timestamp giây |
| `propagation/fixed/keyframes.json` | Mapping object → frame ID keyframe |
| `propagation/fixed/pred_A.json`, `pred_baseline.json`, `pred_B.json`, `pred_C.json` | Track đủ frame, **bao gồm keyframe**, khóa dimensions theo keyframe đầu |
| `propagation/summary.csv` | Mức strict/loose, stationary/moving và tỷ lệ không vẽ/sửa |
| `bev.html` | Viewer offline với A/B/baseline/C/GT |
| `cvat/C/pointcloud.zip`, `pred_c.zip`, `frames.csv` | Bộ point cloud và annotation Datumaro 3D cho C; ba method khác ở thư mục tương ứng |
| `handoff.json` | Object, scene, frame/keyframe ID, nguồn keyframe, SHA-256 code/keyframe và kết quả kiểm tra export |

Đọc `manifest.json` của T02 để ghép frame ID, timestamp, LiDAR path và `global_from_lidar`. `propagation/review_io.py` từ chối prediction thiếu/sai ID, timestamp, transform cảm biến không khớp, dimensions không khóa, hoặc keyframe không bao phủ hai đầu. Không lấp prediction thiếu bằng GT.

Có thể gọi adapter riêng:

```powershell
.\.venv\Scripts\python.exe scripts/build_bev.py --data data/nuscenes --run results/t01-scene-0655 --predictions results/binhan-track41-final/propagation/fixed --out results/binhan-track41-final/bev-review.html
.\.venv\Scripts\python.exe src/cvat/export_track.py --run results/t01-scene-0655 --data data/nuscenes --predictions results/binhan-track41-final/propagation/fixed --method C --out results/binhan-track41-cvat-review
```

Lệnh cũ không có `--predictions` vẫn đọc A/B của T02 như trước. Tích hợp này chỉ hỗ trợ một track xe theo hợp đồng demo T02; chưa phải viewer/export multi-object.

## Kết quả đo trên 41 frame

Keyframe được chọn tại sample **0, 4, 8, 12, 17, 20, 24, 28, 32, 36, 40**. Có 11 keyframe và 30 box tự sinh. Cả bốn method dùng cùng tập này; dimensions và object ID giữ cùng policy.

| Method | Box tự sinh đạt strict | Không vẽ/sửa, tính cả keyframe |
|---|---:|---:|
| A | 0/30 | 0/41 = 0% |
| Baseline LiDAR | 19/30 | 19/41 = 46,34% |
| B | 30/30 | 30/41 = 73,17% |
| C | 30/30 | 30/41 = 73,17% |

B và C đều đạt trên chiếc xe này với budget 11 keyframe. Không so trực tiếp tỷ lệ trên với kết quả B 19/40 trong T08 dùng chỉ một keyframe. Không dùng một track này thay cho benchmark 5 scene trong [báo cáo nuScenes](nuscenes_verification.md).

58 test đạt, bao gồm test tích hợp CLI → nhiều keyframe → BEV → CVAT và hồi quy lệnh BEV/CVAT cũ. Đã kiểm tra đủ 41 frame ở cả 4 export, mỗi export có 1.423.072 điểm XYZ trùng LiDAR gốc; tâm/góc sau đổi ngược từ annotation về global khớp prediction. Sai lệch lớn nhất mỗi thành phần tâm khoảng `4,55e-13` m và rotation matrix khoảng `1,89e-15`.

Edge headless đã render bản có dữ liệu, chuyển tới sample 0/1/17/38/40, bật/tắt lớp C; đã xem ảnh render sample 0 và 40. Log/ảnh kiểm tra trình duyệt giữ local trong thư mục run đầu tiên. Chưa kiểm chứng đủ mọi kích thước màn hình hoặc thao tác bằng chuột thực.

### Giao diện review mới

Đã tách bảng lớp/góc nhìn khỏi vùng point cloud, thêm phát/dừng với tốc độ 1/2/4 frame mỗi giây, nhập số frame, nhảy keyframe tiếp và vạch keyframe trên timeline. Đây là tốc độ duyệt frame của viewer, không phải thời gian sensor thực. Kéo chuột trái hoặc giữa để di chuyển bản đồ; cuộn để zoom; nút căn lại giữ chế độ cận cảnh/toàn cảnh đang chọn. Có điều chỉnh độ sáng điểm nền và thông báo khi frame không có điểm LiDAR trong box GT. Thông báo chỉ là số đếm quan sát, không phải confidence hoặc quyết định xóa box.

Phím tắt khi không nhập liệu: ←/→ chuyển frame, Space phát/dừng, Home/End về đầu/cuối, 1 cận cảnh, 2 toàn cảnh, F căn lại. Trên màn hình nhỏ, bảng điều khiển nằm dưới canvas và có thể vuốt ngang.

Kiểm tra Edge headless tại 1440×1000, 1024×768 và 390×844: không tràn ngang trang, canvas còn đủ vùng xem. Đã kiểm tra C + GT mặc định, tất cả lớp, nhập frame, nhảy keyframe, cảnh báo sample 40, phát/dừng, phím tắt, zoom/reset, màn hình template và nạp HTML qua chọn file; không ghi nhận lỗi JavaScript. 58 test Python vẫn qua sau thay đổi giao diện. Log `ui-check.json` và ảnh `studio-1440.png`, `studio-1024.png`, `studio-390.png` nằm trong `results/binhan-track41-final/`.

## Sửa keyframe rồi tính lại

Copy `keyframe_boxes.json` ra một file mới. Sửa center/yaw hoặc thêm box đã xác nhận, giữ đúng object/frame/timestamp, coordinate_frame global và source manual. Không sửa GT gốc. Chạy:

```powershell
.\.venv\Scripts\python.exe scripts/run_track_demo.py --run results/t01-scene-0655 --data data/nuscenes --keyframes results/my-edited-keyframes.json --out results/my-corrected-track41
```

Dimensions khóa theo keyframe đầu; muốn đổi kích thước toàn track thì sửa dimensions tại keyframe đầu. Lệnh tính lại cả track vào run mới, chấm và xuất lại viewer/zip, giữ nguyên run trước.

Đã kiểm tra bằng cách thêm **GT sample 38** làm keyframe thứ 12 vào bản sao input, chạy ra `results/binhan-track41-corrected-final`. C thay đổi tại sample 37/38/39; sample 0–36 và 40 giữ nguyên. Trước khi thêm, sai số tâm C ở sample 38 khoảng 0,114 m; đây đã là box đạt strict. Thử nghiệm này xác nhận việc tính lại, không phải chứng minh giảm lỗi annotation. Keyframe thêm được lấy từ GT cho phép thử, không phải kết quả annotator vừa chỉnh bằng UI.

## Phần cần Minh/Triết xác nhận tiếp

- Minh tạo task point cloud, label `car`, thuộc tính text cố định `object_id`, rồi import `cvat/C/pred_c.zip` bằng Datumaro 3D 1.0. File ZIP mới đã kiểm tra cấu trúc, PCD và phép biến đổi, **chưa được import/re-export trong CVAT**. Kết quả T12 trước đó chỉ chứng minh prediction B/6 frame.
- Mọi vị trí xuất sang CVAT đều tường minh (`keyframe=true`) để tránh CVAT tự nội suy khác với C. Trường này là cơ chế lưu vị trí của CVAT, không phải số keyframe người vẽ trong metric; dùng `frames.csv` source và `keyframes.json` để biết provenance thật.
- UI chỉnh keyframe và confidence strip chưa được triển khai ở đây. Confidence/point-count flag thuộc T15; phép chấm giữ nguyên threshold hiện tại và chưa đo thời gian user test.
- Ở sample 40, box GT không có điểm LiDAR trong box theo phép đếm của viewer. Việc có annotation và prediction khớp GT không chứng minh vật còn được quan sát; vẫn cần review/flag theo policy của nhóm.
