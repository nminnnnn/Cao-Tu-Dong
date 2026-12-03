# Đối chiếu IoU với nuScenes devkit — 03/12/2026

Thực hiện theo yêu cầu Bình An, bàn giao Triết review T07/T11. Giữ nguyên metric và threshold trong `src/evaluation/geometry.py`, `configs/evaluation.json`; không thay kết quả benchmark bằng một metric khác.

## Devkit cung cấp gì

Trong `nuscenes-devkit==1.2.0` đang cài, hàm cuboid IoU được dùng ở evaluator là `nuscenes.eval.common.utils.scale_iou`. Hàm này chỉ dùng kích thước và giả định hai box đã cùng tâm, cùng hướng. Nó không phải hàm tính IoU hình học cho hai box ở vị trí/góc khác nhau. Ví dụ hai box cùng kích thước nhưng cách xa nhau có scale IoU bằng 1, còn IoU hình học bằng 0.

Nguồn chính thức: [scale_iou và mô tả assumption](https://github.com/nutonomy/nuscenes-devkit/blob/master/python-sdk/nuscenes/eval/common/utils.py), [định nghĩa Average Scale Error](https://github.com/nutonomy/nuscenes-devkit/blob/master/python-sdk/nuscenes/eval/detection/README.md).

## Hai phép kiểm tra đã chạy

1. **Đối chiếu trực tiếp với hàm devkit:** giữ dimensions của prediction/GT, đưa cả hai về tâm `(0,0,0)`, yaw 0, rồi so `iou_3d` của repo với `scale_iou`. Đây là cùng một bài toán aligned IoU.
2. **Đối chiếu geometry có pose:** giữ nguyên tâm/yaw của các cặp prediction–GT. Tạo `nuscenes.utils.data_classes.Box` theo thứ tự size `[width, length, height]`. Lấy footprint từ `Box.bottom_corners()`, khoảng Z từ `Box.corners()`, tính giao polygon bằng Shapely và giao thể tích để so với IoU repo. Phép tham chiếu không dùng `bev_corners` của repo để sinh footprint.

Phép 2 là **devkit geometry + Shapely**, không phải một hàm native full-pose IoU của nuScenes. Đồng thời so các đỉnh BEV của repo với các đỉnh devkit, ghép theo khoảng cách gần nhất vì thứ tự đỉnh hai bên khác nhau.

Phạm vi là cuboid upright, chỉ có yaw theo contract hiện tại. Chưa kiểm chứng IoU với roll/pitch, IoU segmentation hoặc metric AP/NDS của nuScenes.

## Dữ liệu và kết quả

Đọc prediction/GT từ run đã kiểm chứng `results/binhan-nuscenes-20261203-v2`: 5 scene `scene-0655`, `scene-0796`, `scene-0103`, `scene-0061`, `scene-0553`, 4 method A/baseline/B/C và các gap 0.5/1/2/4/8 giây. Không chạy lại hoặc chỉnh sửa thuật toán propagation.

Mỗi tổ hợp scene/method/gap lấy tối đa 100 cặp không phải keyframe, cách đều theo thứ tự output, không chọn theo IoU hay loại bỏ ca lỗi. Gap 0.5 s là dense reference nên không có cặp ngoài keyframe; summary ghi `checked_pairs=0`, không tính là một phép đối chiếu thành công có dữ liệu.

| Phép đối chiếu | Số cặp | Sai lệch tuyệt đối lớn nhất |
|---|---:|---:|
| Repo aligned IoU ↔ devkit `scale_iou` | 8.000 | 0 |
| Repo posed IoU ↔ devkit corners + Shapely | 8.000 | ≈ 1,963 × 10⁻⁸ |

Tất cả đạt dung sai tuyệt đối `1e-7`. Dung sai là điều kiện so sánh số học, không phải ngưỡng chấp nhận chất lượng annotation. Không thay ngưỡng strict/loose sau khi xem kết quả. Đây là kiểm tra lấy mẫu, không khẳng định đã đối chiếu mọi cặp prediction.

65 test Python đạt, gồm 7 test mới: box trùng nhau, lệch tâm, quay 90°, tách nhau theo chiều cao, containment chiều cao, kích thước khác nhau và phản ví dụ cho việc dùng scale IoU thay posed IoU.

## Tái tạo

Từ gốc repo, Python 3.12 và dependencies sẵn có trong `requirements.txt`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/verify_iou_devkit.py --verification-run results/binhan-nuscenes-20261203-v2 --out results/binhan-iou-devkit-20261203
```

Output đã có thì chọn tên run mới. Nếu chưa có run đầu vào, tái tạo theo [kiểm chứng nuScenes](nuscenes_verification.md). Script yêu cầu các file GT/prediction đã sinh; không cần đọc lại raw point cloud trong lượt kiểm tra IoU này.

Đầu ra gồm `pairs.csv` để truy lại object/frame và từng kết quả, `summary.csv` theo scene/gap/method, `report.json` ghi version devkit, git commit, hash source/function/input và dung sai. Bản summary nhỏ chia sẻ trong [handoffs/T09/iou-devkit](../handoffs/T09/iou-devkit/); bảng 8.000 cặp giữ local trong `results/`.

## Cách ghi claim trong báo cáo

Có thể ghi: **“Đã đối chiếu aligned IoU trực tiếp với `scale_iou` của nuScenes devkit; IoU có tâm/yaw khác nhau được kiểm chứng bằng đỉnh box từ devkit kết hợp Shapely trên 8.000 cặp.”**

Không rút gọn thành “IoU full-pose khớp hàm IoU 3D native của nuScenes”, vì đây không phải API mà devkit cung cấp trong phiên bản đã kiểm tra.
