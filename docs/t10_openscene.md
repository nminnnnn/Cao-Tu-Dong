# T10 — Độ trôi của nhãn và sai số propagation trên bốn clip OpenScene

**Kết luận cho demo.** Chọn `near-stationary-vehicle`, frame 440–480. Xe thu dữ liệu đi 50,09 m trong khi tâm GT của xe mục tiêu lệch tối đa 0,349 m so với frame 440. Cả 41 hộp của xe đều có điểm LiDAR. Với 6 keyframe và 35 frame dự đoán, phương pháp B đạt strict ở 32 frame, C đạt ở 34 frame. Dùng clip này để minh họa tác dụng của bù chuyển động ego. Với xe mục tiêu đang di chuyển trong ba clip còn lại, cần xem lại nhiều frame hơn.

## 1. Ghép frame, kiểm tra thời gian và hệ tọa độ

Đã chạy lại trên OpenScene v1.1 Mini, log `2021.06.28.16.29.11_veh-38_01415_01821`, nền mã `99570b7`. Bốn đoạn có 164 lượt frame, 163 frame riêng vì hai đoạn dùng chung frame 240. Đã đọc 1.304 ảnh thuộc 8 camera, kiểm tra 163 PCD, ghép frame ID và timestamp của metadata với manifest và kiểm tra timestamp của từng cuboid. Các bước thời gian nằm trong khoảng 499.656–500.457 µs. Mỗi track mục tiêu có đúng một hộp ở mỗi frame.

Loader kiểm tra phép hợp thành `T_global_from_ego @ T_ego_from_lidar = T_global_from_lidar` với dung sai tuyệt đối 1e-8. Manifest qua kiểm tra ma trận rigid. Trong log này, hai ma trận từ ego và LiDAR sang global trùng nhau trong dung sai và cho cùng tổng 3.121.698 lượt điểm nằm trong các hộp. Các phép kiểm tra này xác nhận tính nhất quán nội bộ. Độ chính xác tuyệt đối của pose ngoài thực địa vẫn cần mốc đo độc lập.

| Clip | Frame log | Track xe mục tiêu | Quãng đường ego (m) | GT mục tiêu lệch tối đa từ đầu (m) | Ít điểm nhất trong hộp mục tiêu | Hộp GT có 0 điểm / tổng |
|---|---|---|---:|---:|---:|---:|
| near-stationary-vehicle | 440–480 | `b3ac1610e15b54fa` | 50,089 | 0,349 | 12 | 151 / 2.682 |
| ego-stationary | 0–40 | `c9d09ed9289659c3` | 0,127 | 38,234 | 32 | 221 / 5.015 |
| ego-turn | 200–240 | `284e02c314dc5d3b` | 105,178 | 108,111 | 614 | 415 / 4.762 |
| moving-vehicle | 240–280 | `d5338ab6d5255f2a` | 160,919 | 133,781 | 19 | 250 / 4.055 |

Trong 16.514 lượt hộp GT, 1.037 lượt có 0 điểm LiDAR. Cả bốn track mục tiêu đều có điểm ở mọi frame. Giữ nguyên nhãn gốc và dùng số điểm để ưu tiên review. Các tổng trên tính theo từng clip, gồm hai lượt của frame 240.

## 2. Đối chiếu cọc tiêu và rào chắn với LiDAR

Trong mỗi clip, với từng loại vật mốc, chọn track có nhiều frame quan sát nhất, sau đó ưu tiên tổng số điểm cao hơn khi hòa. Tại quan sát đầu, giữa và cuối track, đã đọc lại PCD, đếm điểm trong cuboid 3D và đối chiếu với số đếm của loader. Mọi phép đếm trong 24 quan sát đều khớp. Bảng dưới liệt kê hai clip cần điều tra. File `landmarks.csv` có cả hai clip đối chứng, vector dịch chuyển từng trục, frame ID và đường dẫn PCD.

| Clip và vật mốc | Track | Frame đầu / giữa / cuối | Độ lệch tâm global từ đầu (m) | Số điểm trong hộp |
|---|---|---|---|---|
| ego-turn · cọc tiêu | `d6afddd5388c500e` | 200 / 220 / 240 | 0 / 0,488 / 0,867 | 16 / 13 / 1 |
| ego-turn · rào chắn | `ab97f79769f65953` | 200 / 220 / 240 | 0 / 0,996 / 0,605 | 3 / 12 / 5 |
| moving-vehicle · cọc tiêu | `69e86d7d53fd5256` | 240 / 253 / 265 | 0 / 0,853 / 1,303 | 3 / 26 / 2 |
| moving-vehicle · rào chắn | `90dadb3616a65946` | 240 / 241 / 242 | 0 / 0,111 / 0,119 | 9 / 7 / 5 |

Ở ảnh BEV của cọc tiêu trong `moving-vehicle`, cụm 26 điểm ở frame 253 nằm lệch về phía Y âm so với tâm GT đầu. Đến frame 265, tâm GT lệch 1,303 m và hộp chỉ chứa 2 điểm. Trong `ego-turn`, frame 240 chỉ còn 1 điểm trong hộp cọc tiêu. Dữ liệu xác nhận độ dịch tâm nhãn trong hệ global. Cả điểm và hộp đều dùng pose của log để chuyển sang global, nên chưa thể tách đóng góp của sai số pose, sai số nhãn hoặc chuyển động thật của vật mốc. Rào chắn ở frame 240–242 chỉ cung cấp bằng chứng cho ba frame đó.

## 3. So sánh propagation với cùng ngân sách keyframe

Chọn khoảng keyframe 4 giây từ cấu hình chung để kiểm tra T10. Mỗi phương pháp nhận cùng 6 keyframe của một xe trong mỗi clip. So prediction với GT theo đúng track và frame. Bảng ghi số frame tự động đạt strict trên **35 frame dự đoán**. Chỉ số chính thức `no_draw_no_edit_rate` trong CSV dùng mẫu số **41**, gồm cả 6 keyframe. Ví dụ C trên clip demo có 34/35 dự đoán đạt và tỷ lệ chính thức là 34/41 = 82,9%.

| Clip | A · giữ hộp trong LiDAR | Baseline · nội suy trong LiDAR | B · giữ hộp global | C · nội suy global |
|---|---:|---:|---:|---:|
| near-stationary-vehicle | 12 | 14 | 32 | 34 |
| ego-stationary | 19 | 21 | 19 | 21 |
| ego-turn | 10 | 11 | 10 | 7 |
| moving-vehicle | 0 | 4 | 7 | 11 |

Ngưỡng strict cho xe là sai số tâm ≤ 0,3 m, sai số yaw ≤ 5° và 3D IoU ≥ 0,7 đồng thời. Trên clip demo, sai số tâm trung bình của A/B/C lần lượt là 5,721 / 0,145 / 0,090 m. Cả 16 tổ hợp clip và phương pháp đều có 0 prediction thiếu và 0 ghost trên track được chọn. C không đạt strict ở 28/35 frame dự đoán trong `ego-turn`. Có thể dùng chính các dòng `method=C`, `status=predicted`, `ok_strict=False` trong log để chọn frame review.

**Phạm vi kết luận.** Đây là phép đo trên bốn track xe trong bốn clip của một log, với một khoảng keyframe. Việc phân nhóm chuyển động trong bộ chấm dựa vào độ giãn giữa các tâm GT với ngưỡng 0,5 m. Độ trôi quan sát được trên cọc tiêu có thể vượt ngưỡng này. Khi trình bày kết quả theo loại chuyển động, cần có nguồn xác nhận độc lập cho nhãn đứng yên. T10 bàn giao dữ liệu đánh giá và ảnh đối chiếu, phần tích hợp CVAT/BEV thuộc bước sau.

**Bằng chứng và tái tạo.** Bộ test repo chạy đạt 75/75. Lệnh chạy từ dữ liệu gốc, tên các file kết quả và hướng dẫn đọc CSV nằm trong [bản bàn giao T10](../handoffs/T10.md).
