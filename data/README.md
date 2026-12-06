# Dữ liệu demo

## OpenScene v1.1 Mini, bốn đoạn với 8 camera

Chạy từ thư mục gốc repo trên Windows với Python 3.12 và `curl.exe`.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/setup_openscene_demo.py
```

Nếu đã có `.venv` và dependencies, chạy dòng cuối. Script tải ba gói chính thức khoảng 6,53 GB, tiếp tục phần tải dở và kiểm tra SHA-256. Script chỉ trích xuất log metadata cùng ảnh và LiDAR cần cho bốn đoạn. Chạy lại cùng lệnh nếu mạng bị ngắt. [Các gói OpenScene v1.1](https://huggingface.co/datasets/OpenDriveLab/OpenScene/tree/main/openscene-v1.1)

Các chỉ số dưới đây tính từ 0 trong cùng log `2021.06.28.16.29.11_veh-38_01415_01821`. Mỗi đoạn có 41 frame, tính cả hai đầu.

| Khoảng frame | Tình huống | `track_token` |
|---|---|---|
| 0–40 | Ego đứng yên, xe mục tiêu di chuyển | `c9d09ed9289659c3` |
| 200–240 | Ego đổi hướng khoảng 89° | `284e02c314dc5d3b` |
| 240–280 | Ego đi gần thẳng, xe mục tiêu di chuyển | `d5338ab6d5255f2a` |
| 440–480 | Ego di chuyển, xe mục tiêu gần như đứng yên | `b3ac1610e15b54fa` |

Lệnh thành công sẽ in `Verified 4 clips` và tạo `data/openscene/demo_clips.json`. Manifest ghi ID, timestamp và đường dẫn tương đối tới ảnh và LiDAR của từng frame. Pose, calibration và nhãn 3D nằm trong file metadata của log. Hai đoạn giữa dùng chung frame 240. Các file dữ liệu nằm trong thư mục Git bỏ qua. OpenScene dùng loader riêng (`scripts/run_openscene_demo.py`, xem [bàn giao T02](../handoffs/T02.md)) để chạy lan truyền và chấm. Xem bàn giao [BEV](../handoffs/T21b.md) và [CVAT](../handoffs/T12.md) cho OpenScene.

## T01 — Các scene nuScenes Mini đã dùng trước đây

- Dataset `nuScenes v1.0-mini`
- Thư mục local `data/nuscenes`
- Kênh LiDAR `LIDAR_TOP`

## Scene đã xác minh

Độ khó là ước lượng cho việc lan truyền và kiểm tra cuboid của vật thể trong khoảng sample đã chọn, dựa trên chuyển động và khả năng quan sát. Nhóm chưa đo sai số hoặc thời gian chỉnh sửa.

| Scene | Scene type (tình huống) | Độ khó dự kiến | Khoảng sample (tính từ 0) | `instance_token` | `sample_token` đầu | `sample_token` cuối |
|---|---|---|---|---|---|---|
| `scene-0655` | Xe đỗ, ego di chuyển | Dễ | 0–40 | `f15b074ac8ec45f290fc945a9b16ed0d` | `5991fad3280c4f84b331536c32001a04` | `35833ae5808e4ef186d1fdebac3d9cf6` |
| `scene-0796` | Xe chạy gần thẳng | Trung bình | 11–17 | `1e425c3c4d3c42848f29a7b5c46565e2` | `17723c0411434e48875a93de4db0ecba` | `b2f333255d574bebb6f170beaab6a824` |
| `scene-0103` | Xe mục tiêu rẽ | Khó | 15–21 | `dc762bf1bc694d3e8141bf592f9b1456` | `b22fa0b3c34f47b6a360b60f35d5d567` | `d0ecf474e0e64950aa265cd44b9c9d75` |
| `scene-0061` | Ego rẽ khi xe mục tiêu đứng yên | Trung bình | 18–24 | `61dd7d03d7ad466d89f901ed64e2c0dd` | `bf2938e43c6f487497cda76b51bfc406` | `a34fabc7aa674713b71f98ec541eb2d4` |
| `scene-0553` | Xe có mức quan sát giảm tại sample 12 | Khó khi review | 10–16 | `fb0b1fa4a33a43ea9cc802ba14a40586` | `8bf071b1b92c4ff1bd5016bfb30de3f7` | `05bc09f952ab4cf8b754405f20d503c5` |

**Cách đọc bảng.** `instance_token` xác định vật thể cần theo dõi và giữ nguyên qua các frame. Hai cột `sample_token` xác định frame đầu và frame cuối của đoạn đã chọn, tính cả hai đầu. Ví dụ, dòng `scene-0655` theo dõi cùng một chiếc xe đỗ từ frame 0 đến hết frame 40 (41 frame).

Trong sáu sample đầu của scene-0655, vật thể được gắn nhãn `vehicle.parked` và có lần lượt 2, 2, 4, 10, 7 và 10 điểm LiDAR trong cuboid. Tâm cuboid trong hệ tọa độ global lệch tối đa **0,079 m** so với sample đầu. Ego dịch chuyển **19,87 m** từ sample đầu đến sample cuối.

- Trong scene-0796, tâm xe dịch chuyển 47,77 m và hướng xe đổi khoảng 2° giữa hai đầu đoạn.
- Trong scene-0103, tâm xe dịch chuyển 14,24 m và hướng xe đổi khoảng 58°, trong khi hướng ego gần như giữ nguyên.
- Trong scene-0061, ego đổi hướng 35,4° trong khi tâm xe mục tiêu chỉ dịch khoảng 0,01 m trong hệ global.
- Trong scene-0553, ở sample 11, 12 và 13, visibility_token lần lượt là 4, 1 và 4. Số điểm LiDAR trong cuboid lần lượt là 8, 3 và 8. Nguyên nhân giảm khả năng quan sát ở sample 12 chưa được xác nhận.

## Scene dùng cho demo theo pipeline mới

| Scene | Phạm vi loader | Sample token đầu | Sample token cuối |
|---|---|---|---|
| `scene-0655` | 0–40 (41 sample, khoảng 20 giây) | `5991fad3280c4f84b331536c32001a04` | `35833ae5808e4ef186d1fdebac3d9cf6` |

Phạm vi trên dành cho dữ liệu toàn scene. Demo A/B dùng xe đỗ ở sample 0–40 trong bảng trước. Xem [lệnh tái tạo](../handoffs/T02.md).
