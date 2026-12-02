# RULES.md — Engineering & Vibe Coding Rules

Tài liệu này là hợp đồng làm việc chung của nhóm. Mục tiêu là code nhanh nhưng không biến project thành một tập script khó kiểm chứng.

## 1. Nguyên tắc ưu tiên

Thứ tự ưu tiên khi phải chọn giữa nhiều việc:

1. Đúng coordinate transform và timestamp.
2. Chạy được end-to-end trên dataset demo.
3. Có test và metric chứng minh kết quả.
4. Có thể review và reproduce bởi teammate khác.
5. Sau đó mới làm UI, polish và stretch goal.

Không hy sinh correctness của geometry để lấy thêm tính năng.

## 2. Quy tắc MVP

- Core MVP gồm loader, copy-box baseline, ego-pose propagation, interpolation, metrics và CVAT export.
- Stretch goal chỉ bắt đầu sau milestone M2 đã pass.
- Nếu bị trễ, cắt theo thứ tự: direct CVAT integration → review queue → multi-object → automatic keyframe suggestion.
- Không mở rộng scope chỉ vì một ý tưởng nghe hay nhưng chưa phục vụ demo hoặc metric.

## 3. Quy tắc coordinate và geometry

- Mỗi điểm/cuboid phải có coordinate frame rõ ràng: `lidar_t`, `ego_t`, `global`, `lidar_t1`.
- Tên matrix phải thể hiện hướng, ví dụ `T_global_from_ego`.
- Không dùng tên mơ hồ như `transform`, `pose_matrix`, `new_points` trong core geometry.
- Ghi rõ đơn vị: mét, radian/độ, thứ tự trục và yaw convention.
- Mọi transform phải có test identity, inverse, ego đi thẳng và ego quay 90°.
- Không copy cùng logic matrix vào nhiều file; dùng một module geometry duy nhất.
- Khi chưa chắc chiều matrix, dừng việc khác và tạo test nhỏ trước.
- Không kết luận thuật toán sai trước khi kiểm tra timestamp, calibration và frame pairing.

## 4. Quy tắc object và keyframe

Cuboid phải có tối thiểu:

```text
object_id
frame_id / timestamp
center_x, center_y, center_z
dimension_length, dimension_width, dimension_height
yaw
coordinate_frame
source
```

`source` là một trong `manual`, `copy_box`, `ego_pose`, `interpolation`.

Tạo keyframe hoặc dừng propagation khi object rẽ, tăng/giảm tốc rõ, đổi làn, bị occlusion, có yaw/center discontinuity, ít điểm LiDAR hoặc ra khỏi vùng sensor. Cờ cảnh báo chỉ yêu cầu review, không được tự ý xóa label.

## 5. Quy tắc code

- Dùng Python type hints cho public function.
- Dùng dataclass/schema cho `Cuboid`, `Pose`, `FrameData`.
- Tách computation khỏi I/O: core function không tự đọc file hoặc tự ghi kết quả.
- Một function nên có một trách nhiệm.
- Tên hàm ưu tiên dạng rõ nghĩa như `lidar_to_global()` và `interpolate_yaw_shortest_path()`.
- Validate input ở boundary: thiếu timestamp, dimensions âm, ID trùng hoặc frame không tồn tại phải báo lỗi rõ.
- Không dùng `except Exception: pass`.
- Không hard-code absolute path, sequence ID, frame range hoặc threshold.
- Config để trong `configs/` hoặc CLI.
- Không silent correction, silent clipping hay silent fallback.
- Log method, sequence, frame range, config version và thời gian chạy.
- Comment giải thích “vì sao”, không lặp lại điều code đã nói rõ.

## 6. Quy tắc Vibe Coding / dùng AI

AI được dùng để tăng tốc, không được dùng để bỏ qua trách nhiệm kiểm chứng.

### Trước khi yêu cầu AI viết code

Cung cấp rõ:

- Mục tiêu của module.
- Input/output schema.
- Coordinate frame và đơn vị.
- Các assumption đã được chốt.
- Test case mong muốn.
- File/module được phép sửa.
- Điều không được thay đổi.

Prompt mẫu:

```text
Bạn sửa duy nhất src/propagation/ego_pose.py.
Input là Cuboid trong lidar_t, pose theo convention T_global_from_ego.
Output là Cuboid trong lidar_t1.
Không đổi schema Cuboid, không thêm dependency.
Trước tiên nêu assumption, sau đó code, rồi thêm test cho identity,
ego đi thẳng và ego quay 90 độ.
```

### Sau khi AI tạo code

Người nhận task phải tự kiểm tra:

1. Code có đúng coordinate convention của project không?
2. Có đổi schema hoặc thêm dependency ngoài ý muốn không?
3. Có test edge case không?
4. Có dùng dữ liệu/threshold giả định không?
5. Có lỗi timestamp hoặc ID continuity không?
6. Có thể giải thích từng dòng quan trọng cho teammate không?

Không merge code mà người phụ trách không hiểu.

### Cấm trong vibe coding

- Dán toàn bộ repo vào AI mà không giới hạn file và mục tiêu.
- Chấp nhận code “trông hợp lý” nhưng chưa chạy test.
- Cho AI tự đổi coordinate convention.
- Cho AI tự đặt threshold rồi dùng threshold đó để tuyên bố thành công.
- Dùng AI tạo số liệu benchmark không đo được.
- Ghi trong slide rằng “AI tự động chính xác” khi chưa có evidence.

## 7. Git workflow

Branch:

```text
main
feat/<short-name>
fix/<short-name>
experiment/<short-name>
```

Commit format:

```text
feat: add ego-pose propagation
fix: correct inverse lidar transform
test: add yaw wrap-around cases
exp: compare correction thresholds
docs: update CVAT export guide
```

Mỗi commit nên nhỏ, chạy được hoặc dễ revert. Không commit raw data, credential, local path, video lớn hoặc generated output.

Pull request phải ghi:

- Đã đổi gì và vì sao.
- Chạy bằng command nào.
- Test/sequence nào đã dùng.
- Metric trước/sau nếu có.
- Limitation còn lại.
- File nào bị ảnh hưởng.

Không push trực tiếp `main` sau M1. Tag các mốc ổn định:

```text
v0.1-foundation
v0.2-propagation
v0.3-integration
v1.0-demo
```

## 8. Data và experiment

- Raw data là read-only; không sửa trực tiếp annotation gốc.
- Kết quả để trong `results/<run-id>/`.
- Mỗi result ghi method, config, sequence, frame range, timestamp và git commit.
- Các method phải dùng cùng sequence, object ID, frame range và keyframe.
- Không đổi threshold sau khi thấy kết quả cuối mà không ghi lại.
- Giữ cả prediction và corrected output.
- Tách báo cáo stationary và moving object.
- Số liệu không có file/result/screenshot chứng minh thì không đưa thành claim.

## 9. Testing policy

### Unit test bắt buộc

- Identity transform.
- Forward/inverse transform.
- Ego đi thẳng với object đứng yên global.
- Ego quay 90°.
- Cuboid corners dùng đúng rotation và dimensions.
- Nội suy chạm đúng hai keyframe.
- Yaw đi theo đường ngắn nhất qua ±180°.
- ID và dimensions giữ đúng policy.
- Input thiếu/duplicate keyframe báo lỗi.

### Integration test bắt buộc

```text
loader → propagation → evaluation → export
```

Phải kiểm tra output import/review được trong CVAT hoặc fallback format đã được ghi rõ. Một teammate khác phải chạy được bằng README.

## 10. Code review checklist

Reviewer phải hỏi:

- Coordinate source/target có rõ chưa?
- Có test cho inverse và rotation chưa?
- Timestamp có ghép đúng frame không?
- ID có bị đổi hoặc đứt không?
- Có silent fallback không?
- Có thể chạy lại bằng một command không?
- Kết quả có lưu config và method không?
- Thay đổi có vượt scope task không?
- Claim trong report có evidence không?

## 11. Definition of done

Task chỉ được đánh dấu done khi:

- Deliverable tồn tại đúng nơi.
- Acceptance criterion đạt.
- Có test hoặc evidence phù hợp.
- Không phá task đã pass.
- Teammate khác có thể đọc, chạy hoặc review.
- Known limitation đã ghi lại.
- Nếu task có người dùng kết quả ở bước sau, file bàn giao trong [handoffs/](handoffs/) đã được cập nhật theo mục 14.

“Đã viết code” chưa phải “done”.

## 12. Daily protocol

Cuối mỗi buổi, mỗi người gửi:

```text
Done: đã hoàn thành gì
Evidence: commit, test, result, screenshot hoặc metric
Blocked: blocker cụ thể
Next: hành động tiếp theo
```

Daily sync tối đa 10 phút, chỉ tập trung vào blocker, dependency và checkpoint tiếp theo. Nếu bị block quá nửa ngày, báo ngay; không chờ tới deadline.

## 13. Quy tắc demo và thuyết trình

- Demo tối đa 3 phút.
- Có video/screenshot fallback.
- Demo offline, không phụ thuộc mạng.
- Không dùng số liệu giả.
- Phân biệt `measured`, `assumed`, `projected`.
- Nói rõ giới hạn: ego-pose tốt cho ego motion; object có chuyển động riêng cần interpolation/keyframe review.
- Thông điệp chính:

> Giảm thao tác lặp lại, không loại bỏ con người. Đặt cuboid một lần, propagate phần dễ, review phần khó.

## 14. Bàn giao kết quả cho người làm bước sau

Khi hoàn thành một task có đầu ra cho đồng đội, AI đang hỗ trợ người giao phải tạo hoặc cập nhật `handoffs/<mã-task>.md` theo [mẫu bàn giao](handoffs/README.md) ngay trong thay đổi hoàn thành task. Một task dùng một file cho tất cả người nhận. Khi đầu ra thay đổi, cập nhật đúng file đó. Người phụ trách kiểm tra nội dung trước khi đánh dấu task hoàn thành.

- Ghi người giao, người nhận, task tiếp theo, kết quả thực tế, cách lấy hoặc tái tạo từng đầu ra, cách sử dụng, bằng chứng đã kiểm tra và giới hạn còn lại.
- Đặt file mẫu nhỏ có thể chia sẻ trong `handoffs/<mã-task>/` và liên kết từ file bàn giao. Với point cloud nuScenes, dữ liệu thô hoặc kết quả lớn, ghi phiên bản dataset, scene/sample token, kênh cảm biến, đường dẫn tương đối và lệnh lấy hoặc tạo lại. Tuân thủ quy tắc dữ liệu của repo.
- Ví dụ cho Minh: Thịnh bàn giao scene, các frame và cách mở đúng point cloud. Bình An bàn giao prediction tương ứng, ghi method, object ID, timestamp, hệ tọa độ và đơn vị. Khi làm T12, Minh liên kết cả hai file bàn giao và kiểm tra prediction khớp scene/frame trước khi export sang CVAT.
- Nếu còn thiếu đầu vào hoặc chưa chạy phép kiểm tra, ghi rõ phần thiếu, người cung cấp và ảnh hưởng đến bước tiếp theo. Chỉ ghi “đã kiểm tra” cho kết quả thực sự quan sát được.
