# Kết quả so sánh cuboid 3D
Clip OpenScene near-stationary-vehicle, track 85c6f7756f9b5cfb. Sáu phương pháp dùng cùng bảy cuboid tại frame 0, 5, 10, 15, 20, 25, 40. Nhãn tham chiếu là cuboid OpenScene. Bảng chấm 34 frame còn lại; ngưỡng strict cho xe là sai tâm ≤ 0,30 m, sai yaw ≤ 5° và IoU 3D ≥ 0,70 đồng thời. Sai số và IoU là trung bình trên các frame dự đoán. Cả sáu phương pháp đều có đủ box.
 
| Phương pháp | Strict | Sai tâm (m) | Sai yaw (°) | IoU 3D |
|---|---:|---:|---:|---:|
| EgoProp | 34/34 | 0.0671 | 0.3667 | 0.8935 |
| BEVTrack | 34/34 | 0.1094 | 0.5294 | 0.8681 |
| MBPTrack | 34/34 | 0.0632 | 0.8066 | 0.8789 |
| M2-Track | 34/34 | 0.0816 | 0.6209 | 0.8735 |
| BAT | 22/34 | 2.7077 | 0.6194 | 0.5837 |
| CVAT | 24/34 | 0.2442 | 0.3657 | 0.8330 |

EgoProp cao nhất về IoU trung bình trên track này. So với nội suy CVAT có thêm 10/34 frame đạt strict. CVAT có sai số yaw trung bình nhỏ nhất, MBPTrack có sai số tâm trung bình nhỏ nhất.

## So sánh trực tiếp với nội suy CVAT

Trong 34 frame cần sinh, EgoProp đạt 34/34 (100%) và CVAT đạt 24/34 (70,6%). Với cùng bảy box người dùng vẽ, EgoProp có thêm 10 frame đạt strict, tăng 29,4 điểm phần trăm. Sai số tâm trung bình giảm từ 24,42 cm xuống 6,71 cm. Sai số yaw trung bình của hai phương pháp chỉ chênh khoảng 0,001°.

## Giao thức
EgoProp và CVAT dùng keyframe hai đầu. CVAT gọi trực tiếp TrackManager.get_interpolated_shapes trong cvat/server:v2.74.1 với bảy box cục bộ nguyên bản, rồi đổi sang global để chấm. Bốn tracker dùng checkpoint nuScenes Car và chạy tiến, reset ở từng keyframe. Đối với BAT và M2-Track, dùng Open3DSOT chính thức, seed 1, nạp strict toàn bộ trọng số, dùng GPU; các toán tử PointNet++ của BAT được nối với MMCV tương ứng. MBPTrack dùng torch.gather cho phép lấy đặc trưng điểm. Kết quả là một lượt đánh giá trên một track, không phải thứ hạng toàn bộ benchmark nuScenes.

## Thời gian
EgoProp khoảng 180 giây từ vẽ đến ghi vào CVAT do người dùng ghi nhận; khoảng 120 giây để vẽ. Các trường processing_seconds đo đọc clip, suy luận và lưu tệp sau khi nạp model. Thời gian ghi CVAT của các tracker chưa đo. runtime_cvat.json chỉ đo nội suy trong bộ nhớ. Không dùng các số offline để tuyên bố thời gian toàn quy trình.


| Tracker | Thời gian xử lý offline (giây) |
|---|---:|
| BEVTrack | 5,66 |
| MBPTrack | 5,00 |
| M2-Track | 3,99 |
| BAT | 3,20 |

## Dữ liệu
ket-qua/comparison.csv là bảng tổng hợp. Trong từng thư mục phương pháp, boxes.csv chứa điểm từng frame, summary.csv chứa các nhóm và mức strict/loose. no_draw_no_edit_rate tính trên cả 41 frame. Các tệp JSON mang tên phương pháp lưu dự đoán global. doi-chieu chứa dữ liệu tham chiếu và ZIP của người dùng. Mã chạy bổ sung nằm trong scripts.

Nguồn BAT và M2-Track: https://github.com/Ghostish/Open3DSOT



## Moving-vehicle · 4 keyframe vẽ tay · Job 72, track 52

Bốn box ở frame 0, 15, 30, 40 đều gần nhất với xe OpenScene `2078f9ad9d39578b` (sai tâm 0,126–0,206 m). Cả sáu phương pháp có đủ 41 box. Bảng chấm riêng 37 frame ngoài keyframe. Strict yêu cầu đồng thời sai tâm ≤ 0,30 m, sai yaw ≤ 5° và IoU 3D ≥ 0,70.

Điểm EgoProp dùng track đã ghi vào CVAT. Chạy lại C từ bốn box cho sai khác tâm tối đa 1.16e-09 m so với track đã ghi. Nội suy CVAT chạy bằng backend 2.74.1. Bốn tracker chạy tiến và khởi tạo lại tại mỗi keyframe.

| Phương pháp | Strict | Sai tâm TB (m) | Sai yaw TB (°) | IoU 3D TB |
|---|---:|---:|---:|---:|
| EgoProp | 28/37 | 0.1833 | 0.5919 | 0.7363 |
| CVAT | 0/37 | 0.9492 | 0.6247 | 0.5063 |
| BEVTrack | 12/37 | 20.3966 | 1.2478 | 0.4520 |
| MBPTrack | 20/37 | 28.5066 | 0.7112 | 0.4567 |
| M2-Track | 27/37 | 0.2114 | 0.9092 | 0.7077 |
| BAT | 9/37 | 31.1510 | 1.0887 | 0.1895 |

### So sánh trực tiếp với nội suy CVAT

Với cùng bốn box vẽ tay ở frame 0, 15, 30 và 40, nội suy CVAT 2.74.1 sinh đủ 37 box. Trong số đó, **0/37** đạt strict. EgoProp đạt **28/37 (75,7%)**, cao hơn **75,7 điểm phần trăm** trên track 52.

Sai số tâm trung bình của CVAT là **94,92 cm**, so với **18,33 cm** của EgoProp, chênh **76,59 cm**. IoU 3D trung bình tăng từ **0,5063** lên **0,7363**. Sai số yaw trung bình gần nhau hơn, lần lượt là **0,625°** và **0,592°**.

Người dùng ghi nhận **1 phút 45 giây (105 giây)** cho toàn lượt EgoProp. Lượt này dùng xe khác với lượt 6 keyframe ở track 51. Chưa đo thời gian thao tác toàn quy trình cho các phương pháp còn lại.

[Bảng tổng hợp](results/benchmark-moving-vehicle-4manual-job72-track52/comparison.csv) · [Điểm từng frame](results/benchmark-moving-vehicle-4manual-job72-track52/per-frame.csv)


## Ego-turn · 7 keyframe vẽ tay · Job 73, track 53

Bảy box tại frame 0, 15, 20, 25, 30, 35, 40 đều khớp gần nhất với xe OpenScene `d5338ab6d5255f2a`. Sai tâm của bảy box tay nằm trong khoảng 0,057–0,241 m. Cả sáu phương pháp trả đủ 41 box. Bảng chấm riêng 34 frame còn lại. Strict yêu cầu đồng thời sai tâm ≤ 0,30 m, sai yaw ≤ 5° và IoU 3D ≥ 0,70.

EgoProp được chấm bằng box đã ghi trong CVAT. Khi chạy lại phương pháp C từ bảy box tay, tâm box sai khác tối đa 1.04e-09 m so với track đã ghi. CVAT dùng nội suy 3D của backend 2.74.1. Bốn tracker chạy tiến và khởi tạo lại ở mỗi keyframe.

| Phương pháp | Strict | Sai tâm TB (m) | Sai yaw TB (°) | IoU 3D TB |
|---|---:|---:|---:|---:|
| EgoProp | 31/34 | 0.1438 | 1.6829 | 0.8082 |
| CVAT | 0/34 | 1.4036 | 2.0155 | 0.4175 |
| BEVTrack | 15/34 | 2.9228 | 6.0969 | 0.5986 |
| MBPTrack | 21/34 | 3.2722 | 2.6346 | 0.6507 |
| M2-Track | 34/34 | 0.1471 | 1.0045 | 0.8269 |
| BAT | 14/34 | 7.9001 | 6.0785 | 0.3652 |

### So sánh trực tiếp với nội suy CVAT

EgoProp đạt 31/34 frame strict (91.2%), CVAT đạt 0/34 (0.0%). Sai tâm trung bình lần lượt là 14.38 cm và 140.36 cm.

Người dùng ghi nhận **3 phút (180 giây)** cho toàn lượt EgoProp. Thời gian toàn quy trình của các phương pháp còn lại chưa được đo trong lượt này.

[Bảng tổng hợp](results/benchmark-ego-turn-7manual-job73-track53/comparison.csv) · [Điểm từng frame](results/benchmark-ego-turn-7manual-job73-track53/per-frame.csv)


## Ego-stationary · 4 keyframe · Job 74, track 54

Bốn box tại frame 0, 5, 15, 40 đều khớp gần nhất với xe OpenScene `d5338ab6d5255f2a`. Sai tâm của bốn keyframe nằm trong khoảng 0,088–0,127 m. Cả sáu phương pháp trả đủ 41 box. Bảng chấm riêng 37 frame còn lại. Strict yêu cầu đồng thời sai tâm ≤ 0,30 m, sai yaw ≤ 5° và IoU 3D ≥ 0,70.

EgoProp được chấm bằng box đã ghi trong CVAT. Khi chạy lại phương pháp C từ bốn keyframe, tâm box sai khác tối đa 1.42e-09 m so với track đã ghi. CVAT dùng nội suy 3D của backend 2.74.1. Bốn tracker chạy tiến và khởi tạo lại ở mỗi keyframe.

| Phương pháp | Strict | Sai tâm TB (m) | Sai yaw TB (°) | IoU 3D TB |
|---|---:|---:|---:|---:|
| EgoProp | 37/37 | 0.1227 | 0.3041 | 0.8378 |
| CVAT | 27/37 | 0.2392 | 0.3038 | 0.8013 |
| BEVTrack | 35/37 | 0.1322 | 0.5506 | 0.8454 |
| MBPTrack | 37/37 | 0.0897 | 0.7423 | 0.8569 |
| M2-Track | 37/37 | 0.1693 | 0.2810 | 0.8085 |
| BAT | 37/37 | 0.1208 | 0.4381 | 0.8460 |

### So sánh trực tiếp với nội suy CVAT

EgoProp đạt 37/37 frame strict (100.0%), CVAT đạt 27/37 (73.0%). Sai tâm trung bình lần lượt là 12.27 cm và 23.92 cm.

Người dùng ghi nhận **khoảng 1 phút 15 giây (75 giây)** cho lượt thao tác EgoProp. Thời gian toàn quy trình của các phương pháp còn lại chưa được đo trong lượt này.

[Bảng tổng hợp](results/benchmark-ego-stationary-4manual-job74-track54/comparison.csv) · [Điểm từng frame](results/benchmark-ego-stationary-4manual-job74-track54/per-frame.csv)

Đoạn giữa hai keyframe 15 và 40 có đủ 24 box do EgoProp sinh (frame 16–39), trong đó 24/24 đạt strict.
