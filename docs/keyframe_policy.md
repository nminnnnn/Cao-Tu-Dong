# Quy tắc keyframe và tính lại track (T14)

Owner: Bình An. Quy ước nền tảng: [tọa độ](coordinate_convention.md).

## Policy đã triển khai

- Đầu vào là keyframe global đã được người dùng xác nhận, timestamp tính bằng giây và khớp timestamp LiDAR trong manifest trong dung sai 1 microsecond.
- Sắp keyframe theo timeline, từ chối frame/ID trùng, timestamp thiếu hoặc sai, geometry không hữu hạn và dimensions không dương.
- Giữ object ID; khóa length/width/height theo keyframe đầu tiên của track cho mọi method, kể cả keyframe sau. Sửa dimensions tại keyframe đầu rồi chạy lại nếu muốn đổi kích thước cả track. Center/yaw của các keyframe được giữ nguyên.
- A giữ box trong LiDAR tại keyframe gần nhất trước đó. B giữ box global tại keyframe gần nhất trước đó. Baseline nội suy center/yaw trong LiDAR; C nội suy trong global. Nội suy dùng tỷ lệ thời gian thực, yaw theo cung ngắn nhất qua ±π.
- Chỉ sinh box trong khoảng keyframe đầu đến keyframe cuối, tính cả hai đầu. Một keyframe chỉ tạo một box. Không ngoại suy sau keyframe cuối và không suy đoán thời điểm xuất hiện/biến mất.
- Khi thêm, sửa hoặc bỏ keyframe, gọi lại `propagate_tracks` với toàn bộ keyframe còn lại để tính lại track. Hàm trả dữ liệu mới, không sửa keyframe hay prediction cũ.
- Benchmark dùng lưới thời gian neo tại keyframe đầu, chọn annotation gần nhất với từng mốc 0.5/1/2/4/8 s và thêm keyframe cuối. Nếu hai annotation cách đều mốc thì chọn annotation sớm hơn; loại lựa chọn trùng. Cách này chịu được jitter timestamp của LiDAR 2 Hz, không bỏ sample chỉ vì khoảng cách là 0.499 s. Các method dùng cùng keyframe ở mỗi gap. Phần chọn keyframe được phép đọc GT; các method chỉ nhận keyframe và metadata cảm biến.
- Riêng gap không lớn hơn `frame_period_s` trong config (hiện là 0.5 s), CLI dùng tất cả annotation làm keyframe theo định nghĩa dense/manual reference của bộ chấm. Vì vậy mốc 0.5 s luôn có tỷ lệ không vẽ/sửa bằng 0 dù timestamp thật bị trôi khỏi lưới lý tưởng.

## Khi nào người dùng cần thêm keyframe

Review và thêm keyframe trước/sau khi vật rẽ, đổi tốc độ hoặc đổi làn; khi center/yaw dự đoán lệch rõ; khi occlusion, point count thấp hoặc vật ra khỏi cảm biến. So sánh với point cloud và ngưỡng chất lượng trong `configs/evaluation.json`.

Không tự đặt ngưỡng gia tốc, yaw-rate hoặc point count để tuyên bố confidence. Phần flag/confidence thuộc T15 của Triết. Cờ review không được tự xóa label.

Với đoạn mất quan sát, người dùng cần tách đoạn và chạy riêng nếu không muốn nối nội suy qua khoảng trống. Phiên bản này chưa có segment/lifecycle schema để tự ngắt track. Không tự coi annotation thiếu là bằng chứng vật biến mất.

## Giới hạn

JSON chỉ lưu yaw: baseline nội suy box upright trong LiDAR, không biểu diễn đủ roll/pitch khi cảm biến nghiêng. A giữ quaternion cục bộ trong phép copy; B/C giữ hình học global. C là nội suy tuyến tính, không bảo đảm đúng khi vật tăng tốc hoặc rẽ giữa hai keyframe. Nếu chênh yaw đúng π, chiều nội suy theo kết quả `atan2` của góc đầu vào; cần thêm keyframe để tránh mơ hồ.

Giới hạn đầu/cuối dùng keyframe có sẵn nên benchmark hiện chưa kiểm chứng khả năng tự phát hiện lifecycle. Đây không phải detector/tracker.
