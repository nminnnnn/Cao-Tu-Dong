# T18 — Video, screenshot và fallback offline

## Artifact ưu tiên

**Viewer tương tác hiện chỉ có nuScenes:** OpenScene v1.1 mới có loader/propagation audit, chưa có BEV/CVAT. Vì vậy video/screenshot UI phải dùng artifact nuScenes bên dưới; nếu chiếu OpenScene thì chỉ dùng bảng/ảnh audit T10/T22 và gắn nhãn algorithm evidence.

Dùng bản đã nhúng dữ liệu nếu có:

```text
results/binhan-track41-final/bev.html
```

Mở trực tiếp bằng Edge/Chrome khi offline. Nếu chỉ có template trong Git:

```text
demo/bev.html
```

Template sẽ hiện file picker; chọn bản `bev.html` đã nhúng trong thư mục `results/`. Template không tự chứa point cloud nên không được dùng làm bằng chứng viewer populated.

## Chuỗi frame cần quay/chụp

Dùng tối thiểu các frame **0, 1, 17, 38, 40**:

1. Frame 0: keyframe bắt đầu, bật C + GT.
2. Frame 1: chuyển frame và cho thấy timeline/status.
3. Frame 17: keyframe giữa track.
4. Frame 38: review frame gần cuối, có thể bật A/B/baseline/C/GT.
5. Frame 40: frame cuối và cảnh báo nếu không có điểm LiDAR trong box GT.

Quay thêm một đoạn bật/tắt layer, next keyframe, play/stop, zoom và pan. Không cần mạng; không quay participant ID, absolute path hoặc secret.

## Cách chuẩn bị viewer

Nếu output chưa tồn tại, làm theo lệnh trong [`docs/track41_handoff.md`](track41_handoff.md):

```powershell
.\.venv\Scripts\python.exe scripts/run_scene_demo.py --data data/nuscenes --scene scene-0655 --object f15b074ac8ec45f290fc945a9b16ed0d --start 0 --end 40 --out results/t01-scene-0655
.\.venv\Scripts\python.exe scripts/run_track_demo.py --run results/t01-scene-0655 --data data/nuscenes --gap 2 --out results/binhan-track41-final
```

Đây là generated local output và không thay thế evidence user test. Lệnh dùng GT để chọn keyframe cho demo; không gọi là annotation hoàn toàn tự động.

## Khi quay video

- Tắt mạng nếu có thể, mở browser ở kích thước cố định và bắt đầu từ frame 0.
- Hiển thị thanh `Offline workspace` và scene/frame label.
- Dùng lời thoại trong [`demo_story.md`](demo_story.md), tối đa 3 phút.
- Ghi lại browser, commit và thời điểm quay trong handoff; không commit video lớn vào Git.
- Nếu có video, lưu tại nơi nhóm thống nhất và ghi đường dẫn/evidence vào `handoffs/T18.md`; repo chỉ giữ instructions và fallback source.

## Screenshot-only fallback

Nếu không thể quay live:

1. Mở `results/binhan-track41-final/bev.html`.
2. Chụp frame 0, 17, 38 và 40 ở cùng kích thước cửa sổ.
3. Lưu local dưới thư mục evidence bị ignore, ví dụ `evidence/t18/`.
4. Ghi từng ảnh, frame, layer và commit trong task sheet.
5. Trình bày slide source cùng các ảnh, đồng thời nói rõ đây là screenshot fallback chứ không phải video.

## Không được tuyên bố

Chưa có evidence thì không nói viewer mở dưới 3 giây, không nói đã đo time saved/edit reduction, không gọi status strip là confidence, và không nói UI drag-edit/CVAT import mới đã hoàn thành. Startup timing T21a phải được đo riêng từ lúc mở file đến khi thấy point cloud + box đầu tiên và ghi vào evidence path.
