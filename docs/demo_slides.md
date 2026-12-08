# T18 — Nguồn slide và roadmap

Đây là slide source dạng Markdown để chuyển sang slide thật. Không commit video hoặc ảnh generated lớn. Mỗi con số phải giữ nhãn `measured`, `assumed` hoặc `blocked` khi đưa lên slide.

## Slide 1 — Problem

**Per-frame editing is repetitive.**

- Cách cũ: chỉnh cuboid ở từng frame.
- Cách mới: đặt keyframe → propagate → review frame rủi ro → export.
- **Product message:** giảm thao tác lặp lại, không loại bỏ con người.

Nguồn: `README.md`, `RULES.md`.

## Slide 2 — Fixed demo contract

- **Interactive viewer dataset:** nuScenes v1.0-mini.
- Scene: `scene-0655`, `LIDAR_TOP`, samples 0–40.
- Object: `f15b074ac8ec45f290fc945a9b16ed0d`.
- Artifact: 41 frames, 11 keyframes (**measured in the viewer artifact**).
- **Algorithm audit dataset:** OpenScene v1.1 Mini, one log with four 41-frame clips; loader/propagation/T22 outputs are separate from the viewer.

Nguồn: `data/README.md`, `results/binhan-track41-final/handoff.json` khi run local, `docs/track41_handoff.md`, `docs/t10_openscene.md`.

## Slide 3 — Workflow comparison

| Layer | Ý nghĩa | Trạng thái |
|---|---|---|
| A | Copy box, không bù ego | **measured geometry artifact** |
| Baseline | Nội suy trong LiDAR | **measured geometry artifact** |
| B | Ego-pose | **measured geometry artifact** |
| C | Ego-pose + interpolation | **measured geometry artifact** |
| GT | Nhãn chuẩn để đối chiếu | reference artifact |

Không trình bày các layer này như kết quả user test.

## Slide 4 — Existing evidence

- NuScenes track demo ghi `B: 30/30` và `C: 30/30` box tự sinh đạt strict trên 41-frame artifact (**measured geometry evidence**).
- OpenScene audit ghi clip `near-stationary-vehicle`: B đạt 32/35 và C đạt 34/35 prediction strict ở gap 4 s; T22 có keyframe-budget curve trên 4 clip (**measured algorithm evidence**, một log).
- Threshold strict/loose là **assumed protocol thresholds** cho tới khi nhóm chốt lại.
- OpenScene chưa có BEV/CVAT; không trình bày output audit như thao tác annotation UI.

Nguồn: `docs/track41_handoff.md`, `docs/t10_openscene.md`, `docs/t22_keyframe_curve.md`, `docs/evaluation.md`.

## Slide 5 — Offline review

- Mở HTML đã nhúng dữ liệu, không cần mạng.
- Duyệt timeline, keyframe tick, layer A/B/baseline/C/GT, zoom/pan, play/stop.
- Status strip hiện “Chưa đánh giá” cho tới khi có confidence/evaluation input phù hợp.
- UI kéo thả cuboid và confidence strip hoàn chỉnh: **not yet available / blocked**.

Nguồn: `docs/demo_video_fallback.md`, `docs/track41_handoff.md`.

## Slide 6 — Three scenes

- NuScenes viewer: parked vehicle (`scene-0655`) để minh họa ego motion.
- OpenScene audit: `near-stationary-vehicle` cho ego-pose, `moving-vehicle` cho object motion, `ego-turn` cho failure/review.
- Turning/occlusion cần keyframe bổ sung và human review.

Dataset boundary: OpenScene loader/propagation hiện chưa nối vào BEV/CVAT. Scene contract: `data/README.md`. Không nói rằng các scene đã được user-test nếu CSV chưa có measured rows.

## Slide 7 — Human-study status

- T06: protocol + `results/manual_baseline.csv` template, **blocked until live observation/evidence**.
- T16: paired manual/tool CSV template, **blocked until participant observations/evidence**.
- Không claim average duration, time saved, edit reduction, usability success hoặc preference.

Nguồn: `docs/human_test_protocol.md`, validator command trong `scripts/validate_human_results.py`.

## Slide 8 — Four-stage roadmap

1. **Geometry:** ego-pose đúng, dimensions khóa, stationary object vẽ một lần.
2. **Motion:** interpolation, extrapolation và keyframe khi rẽ/đổi tốc độ.
3. **Point support:** tinh chỉnh center/yaw/ground height theo point cloud.
4. **Model:** detector 3D pretrained và gợi ý keyframe sau pilot.

Nguồn: `README.md` mục Roadmap kỹ thuật 4 giai đoạn. Đây là roadmap, không phải claim đã hoàn thành.

## Slide 9 — Limits and close

- Ego-pose không giải quyết toàn bộ object motion.
- Occlusion/low point count vẫn cần review.
- T06/T16 và startup timing T21a cần evidence người thật.
- **Close:** “Propagate phần dễ, review phần khó.”

Fallback: `docs/demo_video_fallback.md`.
