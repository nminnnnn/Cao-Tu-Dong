# Quy ước tọa độ cho nuScenes

- Dùng mét và radian. Yaw quanh trục +Z theo quy tắc bàn tay phải. Tâm là tâm hình học của cuboid. Trục dài của box là trục X cục bộ. nuScenes lưu kích thước theo thứ tự width, length, height. JSON dùng các trường có tên length, width, height.
- Quaternion nuScenes có thứ tự w, x, y, z. Calibration đưa điểm LiDAR sang ego. Ego-pose đưa ego sang global. Cả hai lấy từ cùng bản ghi LIDAR_TOP.
- Với vector cột, T_global_from_lidar = T_global_from_ego @ T_ego_from_lidar. Chiều ngược lại dùng nghịch đảo. Đổi hệ cho hướng box bằng cách nhân rotation đích từ nguồn với quaternion của box.
- frame_id là sample token. timestamp_us là timestamp nguyên của LIDAR_TOP. Trường timestamp trong cuboid là cùng mốc tính bằng giây.
- Các file GT và prediction xuất trong global để chấm. Đầu vào BEV dùng point cloud LiDAR cục bộ và nghịch đảo của global_from_lidar trong manifest. JSON cuboid biểu diễn hướng bằng yaw, còn phép đổi hệ và đếm điểm dùng quaternion. Phép chạy demo giả định xe đỗ đứng yên trong global và giữ dimensions của keyframe.

Xem cách chạy và kết quả đối chiếu trong [bàn giao T02](../handoffs/T02.md).

## OpenScene v1.1 (nuPlan)

- `anns["gt_boxes"]` là (x, y, z, length, width, height, yaw) trong hệ **ego**, yaw tính tương đối với hướng ego. Nguồn: script chuyển đổi `create_nuplan_data_with_vis.py` của OpenScene. Tài liệu `dataset_stats.md` không ghi hệ tọa độ.
- Đổi sang global: `center_global = R_global_from_ego @ center_ego + t`, `yaw_global = yaw_ego + heading` của `ego2global`.
- Hệ của điểm PCD (`ego` hoặc `lidar`) được xác định từ số điểm nằm trong box GT của mọi đoạn; cần chênh ít nhất 2 lần, nếu không thì báo lỗi và phải truyền `--points-frame`. Ngưỡng 2 lần là phép kiểm tra an toàn do nhóm đặt.
- Trong manifest OpenScene, trường `global_from_lidar` (giữ tên theo contract) là phép đổi **từ hệ của điểm PCD** sang global.
- frame_id là `token`, object_id là `track_token`, category giữ nguyên `gt_names`.
- Phép đếm điểm không phân biệt được trường hợp cả box và điểm cùng nằm trong hệ lidar. `meta.json` ghi độ trôi tâm của track mục tiêu theo hai giả thuyết hệ box: ở đoạn `near-stationary-vehicle`, giả thuyết `ego` phải trôi rất ít.
