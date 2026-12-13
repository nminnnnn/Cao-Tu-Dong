# Hướng dẫn dùng EgoProp với một job CVAT 3D

Trong lần thử đầu tiên, bạn sẽ theo dõi **một xe qua 41 frame** của scene `ego-stationary`. Bạn vẽ ít nhất hai hộp 3D trên CVAT, dùng EgoProp sinh các hộp ở giữa, kiểm tra trên giao diện nhìn từ trên cao (BEV), rồi ghi kết quả về đúng track trên CVAT.

## 1. Chuẩn bị hai tệp của cùng một scene

| Nơi tải lên | Tệp cho ví dụ ego-stationary | Mục đích |
|---|---|---|
| CVAT, khi tạo task 3D | [ego-stationary.zip](datademo-cvat/ego-stationary.zip) | Hiển thị các lần quét LiDAR để vẽ hộp. |
| EgoProp, trong Cài đặt | [ego-stationary.zip](datademo/ego-stationary.zip) | Cung cấp cùng 41 scan và `poses.csv` để EgoProp biết thời điểm, vị trí và hướng của cảm biến ở từng frame. |

Giữ nguyên hai tệp ZIP. Nếu đã được cấp job CVAT của scene này, bạn có thể dùng ngay job đó. Các gói trong `datademo/` được nhóm phát riêng vì thư mục này nằm trong `.gitignore`.

## 2. Đăng nhập CVAT và mở job

1. Đăng nhập [CVAT của dự án](https://cvat.egoprop.online) bằng tài khoản có quyền sửa annotation trên job thử.
2. Nếu cần tạo job mới, vào **Tasks**, tạo task với nhãn `car`, chọn **pointcloud.zip** ở phần dữ liệu và tạo task. Với bộ demo, để một job bao phủ cả 41 frame theo thứ tự tên tệp.
3. Mở job. Kiểm tra lần lượt frame **0** và **40** có point cloud của đúng scene. Sao chép URL của tab job và giữ tab này để đối chiếu kết quả.

## 3. Vẽ ít nhất hai keyframe cho cùng một xe

1. Tại frame **0**, chọn một xe vẫn nhìn thấy ở frame **40**. Chọn **Cuboid**, nhãn **car**, chế độ **Track**, rồi vẽ hộp ôm sát xe. Ghi lại **Track ID**.
2. Chuyển tới frame **40**. Chọn **chính track vừa vẽ**, chỉnh hộp khớp vị trí và hướng xe. Nếu hộp nội suy đã đúng, đánh dấu frame này là **keyframe** của track.
3. Có thể thêm mốc ở đoạn xe rẽ hoặc đổi tốc độ. Bấm **Save** trên CVAT trước khi chuyển sang EgoProp.

Mốc đầu và mốc cuối quyết định đoạn cần sinh. Muốn sinh đủ đến frame 40, hãy đặt mốc ở frame 40 ngay cả khi hình hộp nội suy tại đó trông đã khớp.

## 4. Đăng nhập EgoProp và nhập link CVAT

1. Mở [EgoProp](https://egoprop.online), bấm **Start** và đăng nhập bằng tài khoản CVAT có quyền trên job.
2. Ở màn hình chọn task, dán **link job vừa sao chép** rồi bấm **Tiếp tục**. Link job có dạng `https://cvat.egoprop.online/tasks/<task_id>/jobs/<job_id>`. Nếu dán link task có nhiều job, chọn đúng job bạn vừa gán nhãn.
3. Trong workspace, mở **Cài đặt → Scene & track**. Ở **Track cuboid**, chọn đúng Track ID đã ghi ở bước 3.

## 5. Tải dataset và mở BEV

1. Trong **Chọn tệp từ máy**, đặt **Nguồn pose** thành **poses.csv và scan PCD**. Cả bốn ZIP trong `datademo/` đều dùng lựa chọn này.
2. Bấm **Chọn tệp**, chọn **ego-stationary.zip**, rồi bấm **Hoàn tất**. EgoProp kiểm tra các tệp, ghép frame với job CVAT và mở BEV khi thành công.
3. Kiểm tra BEV hiển thị điểm LiDAR, hộp của xe và timeline từ **0 đến 40**. Nếu báo lỗi ghép frame, đối chiếu lại scene, job và ZIP đã chọn. Khi ứng dụng báo thiếu track hoặc thiếu hai hộp thủ công, quay lại CVAT, kiểm tra Track ID và lưu các mốc rồi mở lại job.

Với dataset riêng, dùng **một ZIP cho một scene, tối đa 512 MiB**. Nếu dùng định dạng CSV, tải mẫu `poses.csv` trong Cài đặt, đặt CSV ở gốc ZIP và giữ đúng đường dẫn tới từng scan PCD. Chọn đúng nguồn pose nếu dùng gói OpenScene JSON + PCD hoặc nuScenes mini JSON + BIN.

## 6. Sinh hộp và kiểm tra kết quả

1. Trên timeline, kiểm tra frame đầu và cuối đều có ký hiệu **K**. Nếu frame đã có hộp thủ công nhưng hiện **M**, chọn frame, chờ BEV tải xong rồi nhấn **K** để dùng hộp đó làm keyframe. Bạn cũng có thể chọn mốc trong tab **Track**.
2. Bấm **bước 2 – Bắt đầu** để sinh hộp. Nếu chỉ chọn hai mốc 0 và 40, có **39 frame ở giữa** cần sinh.
3. Trong bước **Xét duyệt**, kiểm tra vài frame giữa đoạn và ưu tiên các ô vàng, đỏ. Dùng **Chỉnh sửa box** để chỉnh vị trí, hướng hoặc kích thước khi cần. Màu cảnh báo thể hiện mức ưu tiên kiểm tra.

## 7. Áp dụng và đối chiếu trên CVAT

1. Bấm **Áp dụng vào CVAT**. Trong hộp xác nhận, đối chiếu **task, job, track và số hộp** trước khi đồng ý ghi.
2. Chờ thông báo **Áp dụng vào CVAT thành công**. EgoProp hiển thị thông báo sau khi đã đọc lại track để xác minh.
3. Quay về tab CVAT, tải lại job và kiểm tra đúng Track ID ở một frame giữa đoạn, chẳng hạn frame **20**. Đối chiếu hộp với kết quả vừa duyệt trên BEV.

## Thử lại với scene khác

| Scene | ZIP để tạo task CVAT | ZIP để tải lên EgoProp |
|---|---|---|
| ego-stationary | [ego-stationary.zip](datademo-cvat/ego-stationary.zip) | [ego-stationary.zip](datademo/ego-stationary.zip) |
| ego-turn | [ego-turn.zip](datademo-cvat/ego-turn.zip) | [ego-turn.zip](datademo/ego-turn.zip) |
| moving-vehicle | [moving-vehicle.zip](datademo-cvat/moving-vehicle.zip) | [moving-vehicle.zip](datademo/moving-vehicle.zip) |
| near-stationary-vehicle | [near-stationary-vehicle.zip](datademo-cvat/near-stationary-vehicle.zip) | [near-stationary-vehicle.zip](datademo/near-stationary-vehicle.zip) |
