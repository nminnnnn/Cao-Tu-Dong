# Nhật ký tuần dự án CuoiLop – EgoProp 3D

Phạm vi từ 02 đến 13/12/2026, đối chiếu lịch sử Git của `main` tại `a2dcf52` với [phân công](../README.md#lộ-trình-và-phân-công) và các tài liệu bàn giao. Ngày trong nhật ký là mốc ghi nhận thay đổi trên Git. Người phụ trách task lấy theo phân công, còn phần thực hiện cụ thể dựa trên commit và bằng chứng.

## Tuần 1 · 02–06/12 · Dữ liệu, bộ chấm và demo đầu tiên

| Mốc | Thành viên và đầu ra | Bằng chứng |
|---|---|---|
| 02–03/12 | **Nguyễn Hữu Thịnh (T01–T03, T08)** chọn 5 scene nuScenes mini, chuẩn bị loader và quy ước tọa độ, mở rộng scene xe đỗ lên 41 frame. Bộ test kiểm tra biến đổi thuận/nghịch, đi thẳng và quay 90°. | `67a13a1`, `3651f4e`, [T02](../handoffs/T02.md), [T03](../handoffs/T03.md), [T08](../handoffs/T08.md) |
| 02–03/12 | **Nguyễn Minh Triết (T04, T07, T11)** đưa bộ chấm tự động vào repo. **Đào Bình An (T09, T19)** ghép propagation và nội suy với BEV, CVAT export, rồi kiểm chứng IoU với devkit. | `77b4ec8`, `f4c1016`, `681c9b9`, [định nghĩa metric](evaluation.md) |
| 02–06/12 | **Nguyễn Nhật Minh (T05, T12, T13, T21a/b)** chuẩn bị kiểm tra nhập/xuất cuboid CVAT, bộ xuất Datumaro 3D và BEV ngoại tuyến có timeline, lớp so sánh và chỉnh box. | `64cbb5d`, `d63dc4b`, `0feb8ce`, [T13](../handoffs/T13.md), [T21b](../handoffs/T21b.md) |
| 05–06/12 | **Thịnh (T01, T10)** đóng gói bước chuẩn bị bốn clip OpenScene và audit tọa độ trên dữ liệu thật. **Triết (T20, T22)** thêm loader OpenScene và đường cong theo khoảng keyframe. | `d635bed`, `99570b7`, `27a22d4`, `e57b4b3`, [T10](../handoffs/T10.md), [T22](../handoffs/T22.md) |
| Trong tuần | **Đinh Hữu Thái An (T06, T16, T18)** cập nhật yêu cầu MVP, phân công và quy tắc phối hợp. Chuẩn bị phần đo người dùng và demo cho giai đoạn sau. | `5921b8e`, `ebd68a6`, `a3f1481` |

Cuối tuần, nhóm đã có dữ liệu 41 frame, pipeline sinh và chấm box, cùng BEV để kiểm tra đầu ra. Audit T10 ghi nhận chênh lệch chất lượng giữa các clip và bàn giao log theo frame cho nhóm benchmark.

## Tuần 2 · 07–13/12 · Tích hợp workspace, user test và bàn giao

| Mốc | Thành viên và đầu ra | Bằng chứng |
|---|---|---|
| 08–10/12 | **Triết (T15)** cập nhật confidence v2. Nhóm tích hợp **PCHIP + khớp mẫu LiDAR** vào phương pháp C. **Nhật Minh (T13, T21)** ghép website, extension, BEV sửa box, đồng bộ CVAT và cải tiến timeline/xác thực. | `68ad1f4`, `494974e`, `5f2cd1e`, `d75e521`, [T15](../handoffs/T15.md) |
| 08–13/12 | **Thái An (T06, T16, T18)** bàn giao protocol, kịch bản và nội dung slide. **Thịnh** đo baseline `moving-vehicle` trong 1.214 giây. **Bình An** cập nhật nhật ký hai clip `ego-turn` và `near-stationary-vehicle`. **Triết** cập nhật số đo `ego-stationary`, phân tích cặp T16 đầu tiên và tổng hợp T17. | `f514c64`, PR #19, #24, #26, #27, [T06](../handoffs/T06.md), [T16](../handoffs/T16.md), [T17](../handoffs/T17.md) |
| 12–13/12 | **Thịnh** bổ sung adapter clip đô thị FZI-AURA và chạy đối chứng CVAT Track cho `moving-vehicle`. **Nhật Minh** thêm luồng import dataset, walkthrough và các ca nghiệm thu. Nhóm công bố benchmark bốn scene và tích hợp cấu hình CI/CD cùng runbook triển khai. | `bfea359`, PR #25, `941b61f`, `6ddba3a`, PR #28–#30, [runbook](DEPLOY_RUNBOOK.md) |
| 13/12 | **Triết** ghi nhận cặp T16 thứ hai trên `ego-stationary` (tool trước, manual sau) và bổ sung giới hạn về lượt manual chưa có file export. Nhóm bổ sung script tổng hợp cặp manual/tool để tính saving có thể tái lập. | `c230e6f`, `03945e2`, PR #33, [T16](../handoffs/T16.md), [T17](../handoffs/T17.md) |
| 13/12 | **Nhật Minh** đưa workspace sang chọn scene chuẩn bị sẵn từ danh mục và cho phép tải dataset trực tiếp trong workspace. **Thịnh** công bố [báo cáo so sánh nội suy](../ket-qua-so-sanh.md) và bốn scene chuẩn bị. | `9ebf660`, `272bfe9`, `4a20c2b`, PR #32, [báo cáo so sánh](../ket-qua-so-sanh.md) |

Cuối tuần, T06 có số đo **4/4 clip**. T16 có **hai cặp đo** của cùng một người: `moving-vehicle` (tool nhanh hơn 144 s) và `ego-stationary` (hai lượt gần bằng nhau, lượt manual chưa kiểm chứng bằng file export). T17 là bản nháp có benchmark và phân tích lỗi. Các mốc quay video demo và tái tạo hệ thống trên máy độc lập vẫn cần đối chiếu theo [T18](../handoffs/T18.md) và [T19](../handoffs/T19.md).

Ngày 13/12, workspace chuyển sang chọn scene chuẩn bị sẵn từ danh mục. Nhóm bổ sung [báo cáo so sánh nội suy](../ket-qua-so-sanh.md) trong commit `9ebf660`.

## Đối chiếu lịch sử Git

```powershell
git log --first-parent main --since="2026-12-01" --until="2026-12-14" --date=short --format="%ad %h %s"
git log main --no-merges --since="2026-12-01" --until="2026-12-14" --format="%h %an %s"
```
