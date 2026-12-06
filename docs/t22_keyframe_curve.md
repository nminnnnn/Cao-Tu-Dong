# T22 — Đường cong ngân sách keyframe trên OpenScene

Số liệu **measured** trên 4 đoạn OpenScene (16.514 box, một log), so với **nhãn tự động** của nuPlan. Keyframe cũng lấy từ nhãn đó. Chưa có số đo thời gian thao tác.

Chỉ số: `no_draw_no_edit_rate` = box không phải keyframe đạt ngưỡng / tổng box (keyframe nằm trong mẫu số). "Tối đa" là tỉ lệ khi mọi box không phải keyframe đều đạt. Ở 0,5 s mọi frame là keyframe nên bằng 0.

## Ô tô, mọi track, 4.327 box (%)

| Gap | Mức | Tối đa | A | Baseline | B | C |
|---|---|---:|---:|---:|---:|---:|
| 1 s | strict | 46,4 | 16,2 | 38,7 | 25,1 | 43,0 |
| 2 s | strict | 69,7 | 21,5 | 38,6 | 34,3 | 48,9 |
| 4 s | strict | 81,3 | 23,4 | 29,2 | 36,1 | 43,7 |
| 8 s | strict | 86,3 | 19,5 | 22,4 | 31,7 | 38,7 |
| 1 s | loose | 46,4 | 18,3 | 43,0 | 26,9 | 45,7 |
| 2 s | loose | 69,7 | 24,7 | 53,3 | 38,4 | 59,8 |
| 4 s | loose | 81,3 | 26,2 | 36,5 | 42,1 | 50,7 |
| 8 s | loose | 86,3 | 22,3 | 27,9 | 39,2 | 45,1 |

![Ô tô](../handoffs/T22/curve_vehicle.png)

- C cao nhất trong bốn phương pháp ở mọi gap từ 1 s, cả hai mức. Đỉnh ở 2 s.
- Từ 4 s, B (không cần keyframe sau) cao hơn baseline.
- Sai số tâm trung bình (m) ở 2 s: A 4,14; baseline 0,41; B 2,80; C 0,23.

## Người đi bộ, strict, 2.304 box (%)

| Gap | A | Baseline | B | C |
|---|---:|---:|---:|---:|
| 1 s | 3,1 | 35,0 | 4,6 | 38,8 |
| 2 s | 3,2 | 35,6 | 5,0 | 54,1 |
| 4 s | 2,6 | 29,0 | 4,1 | 51,9 |
| 8 s | 3,0 | 19,5 | 4,0 | 40,0 |

![Người đi bộ](../handoffs/T22/curve_pedestrian.png)

Xe hai bánh chỉ có 11 box nên không kết luận.

## Từng đoạn, ô tô, strict, gap 4 s (%)

| Đoạn | Box | A | Baseline | B | C |
|---|---:|---:|---:|---:|---:|
| ego-stationary | 983 | 61,7 | 65,8 | 61,7 | 65,8 |
| ego-turn | 1.081 | 11,0 | 11,2 | 17,9 | 26,5 |
| moving-vehicle | 966 | 0,9 | 9,6 | 17,3 | 28,2 |
| near-stationary-vehicle | 1.297 | 21,3 | 31,1 | 45,6 | 53,0 |

Chênh lệch giữa các đoạn lớn, nên số gộp phụ thuộc vào cách chọn đoạn.

## Đứng yên và di chuyển — chỉ để tham khảo

Phân nhóm suy từ độ giãn tâm GT (config: 0,5 m), tức là từ chính nhãn dùng để chấm. Nhóm đứng yên vì thế có lợi cho B và C. Độ nhạy theo ngưỡng (ô tô, strict, gap 4 s):

| Ngưỡng | Box đứng yên | B đứng yên / di chuyển | C đứng yên / di chuyển |
|---|---:|---|---|
| 0,5 m (config) | 775 | 77,3 / 27,1 | 79,5 / 36,0 |
| 1,0 m | 1.456 | 73,1 / 17,2 | 79,8 / 25,5 |
| 2,0 m | 1.725 | 69,9 / 13,6 | 78,3 / 20,8 |

Bảng này không loại bỏ tính vòng tròn. Cần nguồn xác nhận độc lập (soát tay) trước khi báo cáo chính thức. Config không đổi.

## Giới hạn

- Một log, 4 đoạn 41 frame; frame 240 thuộc hai đoạn nên được tính hai lần.
- Gồm cả box không có điểm LiDAR.
- Vật cố định trôi trong global khi ego di chuyển (xem [T10](t10_openscene.md)); chưa rõ do pose hay nhãn.
- Baseline và C cần keyframe phía sau; A và B ở đây cũng chỉ chạy tới keyframe cuối.
