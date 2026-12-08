# T18 — Kịch bản demo offline dưới 3 phút

## Thông điệp

> **Đặt cuboid một lần, propagate phần dễ, review phần khó.**
>
> EgoProp 3D giảm thao tác lặp lại nhưng giữ annotator trong vòng lặp; nó không tuyên bố tự động đúng trong mọi trường hợp occlusion hoặc chuyển động phức tạp.

Mọi claim về thời gian người dùng hiện là **blocked / not yet measured**. Các tỷ lệ dưới đây là metric hình học của artifact propagation, không phải time saved.

**Dataset boundary:** viewer tương tác hiện dùng nuScenes `scene-0655`; OpenScene v1.1 mới dùng cho loader/propagation audit và keyframe curve. OpenScene chưa có BEV/CVAT nên không trình diễn như một annotation UI task.

## Run of show

| Thời gian | Hành động | Lời thoại và evidence |
|---|---|---|
| 0:00–0:20 | Giới thiệu vấn đề | “Per-frame cuboid editing lặp lại. Workflow mới chuyển thành keyframe → propagate → review ngoại lệ → export.” Nguồn: `README.md`, `RULES.md`. |
| 0:20–0:45 | Nêu input | “Đây là nuScenes mini, `scene-0655`, `LIDAR_TOP`, sample 0–40, cùng một object ID. Artifact này có 41 frame và 11 keyframe.” Nguồn: `data/README.md`, `docs/track41_handoff.md`. |
| 0:45–1:10 | Cho thấy copy-box drift | Mở layer A và GT; chuyển frame. Giải thích A là baseline copy-box, không bù ego. Không gọi đây là user-time result. |
| 1:10–1:35 | Cho thấy ego-pose/interpolation | Trên viewer nuScenes, bật C + GT; chuyển qua sample 0, 1, 17, 38, 40. Nếu có OpenScene evidence, chỉ chiếu bảng/ảnh T10/T22: clip `near-stationary-vehicle` có B 32/35 và C 34/35 prediction strict ở gap 4 s (**measured algorithm evidence**). Không trộn hai dataset và không gọi đây là user-time result. |
| 1:35–2:05 | Review offline | Bật/tắt A/B/baseline/C/GT, timeline, keyframe tick, play/stop, zoom/pan. Nói rõ viewer offline và status strip hiện đang “Chưa đánh giá” khi chưa có output T15. |
| 2:05–2:30 | Cảnh khó và giới hạn | “Xe rẽ/occlusion cần thêm keyframe và human review. Sample 40 còn có cảnh báo không có điểm LiDAR trong box GT.” Nguồn: `docs/track41_handoff.md`. Không tuyên bố confidence/UI editing đã hoàn thành. |
| 2:30–2:50 | User-study status | “T06/T16 có protocol và CSV contract; timing thật sẽ được ghi sau khi participant chạy. Chưa claim time saved, edit reduction hay preference.” Mở `docs/human_test_protocol.md`. |
| 2:50–3:00 | Fallback/closing | Nếu live demo lỗi, mở ảnh/screenshot hoặc HTML đã nhúng theo `docs/demo_video_fallback.md`. Kết: “Propagate phần dễ, review phần khó.” |

## Claims được phép dùng

- **Measured:** output/handoff đã ghi có 41 frame, 11 keyframe; các kiểm tra geometry/export và metric propagation trong artifact tương ứng.
- **Assumed:** ngưỡng strict/loose trong `configs/evaluation.json` và `docs/evaluation.md` khi được trình bày như threshold protocol.
- **Blocked / not yet measured:** thời gian annotation, time saved, số frame người dùng sửa trong T06/T16, startup open-to-first-render dưới 3 giây, confidence usability, drag-edit completion, participant preference và video completion.

## Chuẩn bị trước rehearsal

1. Chạy/tái tạo viewer theo `docs/track41_handoff.md` nếu thư mục `results/binhan-track41-final/` chưa có.
2. Mở `results/binhan-track41-final/bev.html` bằng Edge/Chrome offline.
3. Kiểm tra trước các sample 0, 1, 17, 38, 40 và layer C + GT.
4. Chuẩn bị screenshot/video fallback theo `docs/demo_video_fallback.md`.
5. Không mở devtools, raw path, participant CSV hoặc số benchmark không có nguồn trong lúc trình bày.
