# Đặc tả & thiết kế EgoProp 3D

Tài liệu này gom các quyết định thiết kế đã chốt của dự án N1-02B thành một tài liệu tham chiếu. Nó **không lặp lại** kiến trúc tổng thể (xem [architecture.md](architecture.md)), không thay quy ước tọa độ (xem [coordinate_convention.md](coordinate_convention.md)) và không thay bộ chấm (xem [evaluation.md](evaluation.md)). Mục đích là để người mới đọc được phải thiết kế từ đâu và vì sao.

Nhãn số liệu dùng xuyên suốt: **measured** = đo thật, **assumed** = giả định, **projected** = tính từ measured cộng giả định.

## 1. Mục tiêu và phạm vi

| | Nội dung |
|---|---|
| Vấn đề | Gán nhãn cuboid 3D lặp lại ở từng frame là nút thắt: annotator vẽ lại cùng một xe ở 41 frame dù xe đứng yên trong global |
| Giải pháp | Vẽ cuboid ở các keyframe đã xác nhận, để phần mềm nội suy phần còn lại, rồi đưa frame rủi ro cho người xét duyệt |
| Trong phạm vi | Một track cuboid, một job CVAT 3D, 4 phương pháp so sánh (A / baseline / B / C), BEV ngoại tuyến, export CVAT |
| Ngoài phạm vi | Detector/tracker mới, nhiều object cùng lúc trong một viewer, học mô hình, đa người dùng trên một state-dir |

Thông điệp sản phẩm: **giữ người trong vòng lặp ở frame khó, bỏ chỉnh sửa lặp lại ở frame dễ.**

## 2. Contract dữ liệu

Một cuboid tối thiểu gồm:

```text
object_id, frame_id, timestamp, center_x/y/z,
dimension_length/width/height, yaw, coordinate_frame, source
```

- `source` thuộc `manual`, `copy_box`, `ego_pose`, `interpolation`.
- Mọi transform phải nêu hệ nguồn và hệ đích trong tên, ví dụ `T_global_from_lidar`. Không dùng tên như `transform` hay `pose_matrix`.
- Khi chưa chắc chiều ma trận, dừng việc khác và viết test nhỏ trước (quy tắc trong [RULES.md](../RULES.md)).

Ba phương pháp sinh box dùng chung một đầu vào và khác nhau ở cách xử lý chuyển động:

| Phương pháp | Ý nghĩa | Hệ để nội suy |
|---|---|---|
| A — Copy box | Copy cuboid trước đó, không bù chuyển động | — |
| Baseline — Nội suy không bù ego | Nội suy trong hệ cảm biến, mô phỏng thói quen mặc định | `lidar` |
| B — Ego-pose | Bù chuyển động của xe | `global` |
| C — Ego-pose + interpolation | Bù ego-pose **và** nội suy chuyển động vật thể | `global` |

C là phương pháp nhóm đề xuất; A và baseline tồn tại để chứng minh C thực sự tốt hơn.

## 3. Thiết kế phương pháp C

```mermaid
flowchart TD
    KF["Keyframe đã xác nhận<br/>(global)"] --> PCHIP["Nội suy center XY bằng PCHIP<br/>theo timestamp"]
    KF --> Z["Nội suy tuyến tính Z"]
    KF --> YAW["Nội suy yaw theo cung ngắn nhất"]
    KF --> DIM["Khoá length/width/height<br/>theo keyframe đầu"]
    PCHIP --> FIT["Khớp mẫu LiDAR<br/>(bước 0,2 m, tối đa ±3 m)"]
    FIT --> BOX["Cuboid frame trung gian"]
    Z --> BOX
    YAW --> BOX
    DIM --> BOX
    BOX --> CONF["T15 v2: point_misfit<br/>+ motion_mismatch → xanh/vàng/đỏ"]
    CONF --> REVIEW["Hàng đợi review ưu tiên"]
```

Quyết định thiết kế và lý do:

| Quyết định | Lý do |
|---|---|
| Nội suy trong hệ `global`, không phải hệ cảm biến | Vật đứng yên trong global vẫn đúng khi xe rẽ; nội suy ở hệ cảm biến sẽ kéo box theo xe |
| PCHIP thay cho nội suy tuyến tính | Tránh overshoot ở frame bám keyframe khi vật đổi hướng |
| Z nội suy tuyến tính, yaw theo cung ngắn nhất | Không có đủ tín hiệu độ cao để làm tốt hơn; yaw ±180° phải đi đường ngắn nhất |
| Khóa dimensions theo keyframe đầu | Yêu cầu của MVP; sửa kích thước phải sửa cả track |
| Khớp mẫu LiDAR chỉ khi manifest có `lidar_path` | Không có mẫu thì C trả về box PCHIP, không lỗi |
| Chỉ sinh box trong khoảng keyframe đầu–cuối | Không ngoại suy thời điểm xuất hiện/biến mất — việc đó thuộc công việc khác |

**Giới hạn đã biết:** bước khớp LiDAR làm sai số tâm ở người đi bộ tăng từ 0,14 m lên 1,14 m khi gap 4 s. Đề xuất chỉ khớp LiDAR cho ô tô, nhưng đây là quyết định **sau khi đã xem kết quả**, phải kiểm lại trên dữ liệu khác. Số liệu chi tiết ở [T17](../handoffs/T17.md).

## 4. Quy tắc thêm keyframe

Đầy đủ ở [keyframe_policy.md](keyframe_policy.md). Tóm tắt cho người dùng: thêm keyframe trước/sau khi vật rẽ, đổi tốc độ hoặc đổi làn; khi center/yaw dự đoán lệch rõ; khi occlusion, point count thấp hoặc vật ra khỏi cảm biến.

Khi thêm, sửa hoặc bỏ keyframe, phải gọi lại hàm sinh track với **toàn bộ** keyframe còn lại. Hàm trả dữ liệu mới, không sửa prediction cũ.

Không tự đặt ngưỡng gia tốc, yaw-rate hoặc point count để tuyên bố confidence. Cờ review chỉ yêu cầu xem lại, **không tự xóa label**.

## 5. Thiết kế mức tin cậy (T15 v2)

Cờ không phải điểm số mà là ba mức xanh / vàng / đỏ, tính từ hai tín hiệu:

| Tín hiệu | Ý nghĩa |
|---|---|
| `point_misfit` | Mẫu LiDAR trong box không khớp vị trí box đề xuất |
| `motion_mismatch` | Chuyển động quan sát được khác với chuyển động mà các keyframe cho phép |

`run_t15.py` ghi `confidence.csv` với khoá ghép `(clip_id, method, gap_s, frame_id, object_id)`. Box do người kéo sửa lưu riêng, không ghi đè file này.

**Trade-off đã đo (ô tô, gap 4 s):** bắt được 96,3% box sai nhưng phải review 66,5% tổng số box — khoảng 6/10 box bị gắn cờ thực ra đạt. Đây là đánh đổi recall cao lấy precision thấp, chọn để không bỏ sót lỗi.

## 6. Thiết kế giao diện và vòng đời review

Vòng đời chuẩn:

```text
đăng nhập → mở job → gắn dataset → chọn track + keyframe
→ Bắt đầu → review theo timeline → sửa → Áp dụng vào CVAT → xác nhận
```

Quyết định thiết kế:

- **Áp dụng có bước xác nhận.** Hộp thoại hiển thị máy chủ, task, job, track và số box thay đổi trước khi ghi. Không ghi âm thầm.
- **Đọc lại sau khi ghi.** Chỉ báo thành công sau khi đối chiếu dữ liệu đã lưu, kèm link tới đúng frame.
- **Bản chỉnh sửa tách riêng.** Không ghi đè prediction gốc; giữ cả hai để so sánh.
- **Cờ confidence chỉ là ưu tiên xem**, không tự áp tinh chỉnh. Áp cho box đúng sẽ làm hỏng phần lớn số đó.
- **BEV ngoại tuyến.** File HTML đóng gói điểm và box, mở bằng Edge/Chrome không cần mạng — dùng cho demo khi server lỗi.

Chi tiết thành phần giao diện ở [architecture.md](architecture.md#thành-phần-trong-repo).

## 7. Thiết kế đo lường người dùng

| Quyết định | Lý do |
|---|---|
| So sánh **cặp** manual/tool trên cùng participant, scene, object, repetition | Loại bỏ ảnh hưởng của khác biệt giữa người và clip |
| Counterbalance thứ tự manual→tool và tool→manual | Lượt thứ hai luôn được lợi vì đã quen task; đảo thứ tự để cân bằng |
| Bấm giờ chỉ khi task sẵn sàng, dừng sau QC + save/export | Đo đúng phần việc gán nhãn, không tính setup |
| Keyframe 6 frame theo gap 4 s | Cùng bộ keyframe cho mọi method trong benchmark |
| Ghi rõ `measured` / `assumed` / `projected` | Không lẫn số đo với ngoại suy |

Hai cặp đã đo (13/12, cùng một người):

| Clip | Manual | Tool | Chênh lệch |
|---|---:|---:|---:|
| `moving-vehicle` | 938 s | 794 s | tool nhanh hơn 144 s (~15%) |
| `ego-stationary` | 964 s | 965 s | gần như bằng nhau |

Giới hạn đã ghi ở [T16](../handoffs/T16.md) và [T17](../handoffs/T17.md): cùng một người, lượt manual của cặp thứ hai chưa có file export để kiểm chứng, và cả hai lượt tool đều tính cả thời gian người đo tự vẽ keyframe.

## 8. Quyết định về phạm vi MVP

Theo [RULES.md](../RULES.md), thứ tự ưu tiên là: đúng transform và timestamp → chạy end-to-end trên dataset demo → có test và metric → review được → mới làm UI. Stretch goal chỉ mở sau khi core ổn định; nếu trễ thì cắt theo thứ tự: tích hợp CVAT trực tiếp → review queue → multi-object → gợi ý keyframe tự động.

## 9. Danh mục tài liệu

| Nhóm | Tài liệu |
|---|---|
| Đặc tả & thiết kế | Tài liệu này, [architecture.md](architecture.md), [coordinate_convention.md](coordinate_convention.md), [keyframe_policy.md](keyframe_policy.md), [evaluation.md](evaluation.md) |
| Giao thức và kế hoạch thí nghiệm | [human_test_protocol.md](human_test_protocol.md), [keyframe_policy.md](keyframe_policy.md) |
| Kiểm thử | [testing.md](testing.md) |
| Bàn giao và kết quả | [handoffs/](../handoffs/README.md), [tài liệu bàn giao theo tuần](weekly-logs.md) |
| Triển khai | [DEPLOY_RUNBOOK.md](DEPLOY_RUNBOOK.md), [EGOPROP_DEPLOY_CHECKLIST.md](EGOPROP_DEPLOY_CHECKLIST.md) |
| So sánh kết quả | [ket-qua-so-sanh.md](../ket-qua-so-sanh.md), [T22](../handoffs/T22.md), [T17](../handoffs/T17.md) |
