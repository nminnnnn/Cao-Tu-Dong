# WEB-EXT – Website, extension và workspace EgoProp local

- Người giao / ngày cập nhật: Codex theo yêu cầu triển khai của người dùng, 09/12/2026.
- Người nhận / task dùng tiếp: nhóm tích hợp CVAT và user test; nghiệm thu vòng chỉnh sửa trên job thử thực tế.
- Đầu vào: [logic-web-exten](../logic-web-exten), [RULES.md](../RULES.md), các module propagation, confidence, geometry sẵn có. Không sửa các thuật toán hiện hữu hoặc dữ liệu thô.

## Kết quả

| Đầu ra | File hoặc cách tái tạo | Dùng để làm gì |
|---|---|---|
| Website bắt đầu và hướng dẫn | `web/dist/index.html`, `guide.html`, `landing.js`, `style.css` | Nhập URL job, kiểm tra origin/task/job/frame, mở local; không analytics |
| Workspace BEV | `web/dist/review.html`, `review.js` | Chọn track/scene, xem frame chưa gán nhãn, timeline, T15, xác nhận áp dụng và nhận chỉnh sửa |
| Dịch vụ Python | `src/local_app/`, `scripts/serve_egoprop.py` | Loopback API, xác thực CVAT, mapping, C/T15 v2, lưu phiên, PATCH một track/readback |
| Extension Chrome/Edge MV3 | `extension/` | Lấy URL tab CVAT khi bấm; chuyển frame từ URL; tùy chọn dùng lại tab EgoProp còn hợp lệ |
| Gói static và ZIP extension | `python scripts/package_web_extension.py` | Tạo `results/egoprop-release/website/` và `egoprop-extension.zip` |
| Hướng dẫn chạy/QA/giới hạn | [web/README.md](../web/README.md) | Thiết lập và nghiệm thu trên job thật |

Phiên local lưu theo origin/task/job/track/scene, có mapping, snapshot, keyframe thủ công, prediction revision, confidence, vị trí frame và trạng thái ghi. Không lưu token xuống file. GET mở trang không ghi annotation. Thay đổi dữ liệu cần đúng Host/Origin và CSRF của trang local.

Backend dùng phương pháp C hiện hữu (PCHIP global XY và template fitting LiDAR) rồi tính T15 v2 từ box thực. Không dùng GT. Khi áp dụng, giữ nguyên shape thủ công gốc, dimensions, attributes, occlusion, shape ngoài phạm vi và các track khác; chỉ thay shape được ghi nhận là prediction của EgoProp. Track được đọc lại trước khi ghi để phát hiện thay đổi, sau khi ghi để kiểm chứng, và sau mất phản hồi để tránh ghi lặp. Box sửa được nhận lại và bảo vệ, không tự động chọn làm keyframe mới.

Mapping dùng chỉ số annotation CVAT, tách khỏi số frame nguồn theo start/step. Kiểm tra tên PCD theo metadata task, deleted frames, thứ tự, timestamp, rigid pose và dữ liệu point cloud. Fingerprint scene/pose/PCD được kiểm tra lại trước khi sinh hoặc ghi.

## Cách sử dụng và kiểm tra

1. Tại root repo, dùng Python đã cài `requirements.txt`:

   ```powershell
   .venv/Scripts/python.exe scripts/serve_egoprop.py --cvat http://localhost:8080
   ```

2. Mở `http://127.0.0.1:8000`. Trên trang local, nhập API access token Bearer (hoặc Token cũ), đọc job 3D rồi chọn track. Liên kết manifest, frames.csv và thư mục gốc LiDAR theo hướng dẫn. Các đường dẫn nằm trong `--scene-root`.
3. Xác nhận keyframe và chạy C/T15. Trước khi mở CVAT để sửa, dùng Copy frame link của phiên bản đang cài và đối chiếu tên PCD. Bật ghi trên **job thử** bằng `--allow-write`, áp dụng rồi kiểm tra readback.
4. Sửa trong CVAT, Save, quay về BEV và tải lại. So footprint/frame/file/track với CVAT. Dùng lại cùng job qua extension để đối chiếu hai lối mở.

### Bằng chứng đã quan sát

- **66 test Python pass** trong bộ local_app + propagation methods + geometry + template fit + confidence. Lệnh đầy đủ trong `web/README.md`. Bộ mới dùng binary PCD tổng hợp và CVAT giả lập, chạy thuật toán thật.
- **9 test Node pass** cho parser dùng chung và popup Chrome API giả lập: frame 0/21, URL sai, không chuyển query token, tái sử dụng đúng tab và permission MV3.
- **Edge headless browser smoke pass** ở desktop 1440px và mobile 390px: website mở cùng `/open`, frame 21, 41 frame/6 keyframe/35 prediction, xác minh link, xác nhận áp dụng, tải lại giữ frame và không lỗi JavaScript/tràn ngang.
- Ảnh thực tế từ QA: `results/egoprop-browser/landing-desktop.png`, `review-desktop.png`, `landing-mobile.png`, `review-mobile.png`. Đây là scene tổng hợp, không phải benchmark độ chính xác hoặc dữ liệu CVAT thật.
- Đã đọc `/api/server/about` của CVAT tại `localhost:8080`: **2.74.1**. Đã đọc OpenAPI `/api/schema/` với Accept JSON để kiểm tra trailing slash, tracked shape/track/PATCH, Bearer và Token. Bản schema QA nằm trong `results/egoprop-browser/cvat-schema.json`.
- Đã chạy đóng gói website/extension và kiểm tra cú pháp Python/JavaScript. Sản phẩm chạy offline với các dependency của repo; Playwright chỉ phục vụ QA.

## Giới hạn và phần cần nghiệm thu tiếp

- **Chưa chạy vòng đọc/ghi annotation có xác thực trên CVAT thật**. Cần tài khoản có quyền, scene/mapping và job 3D thử. Không có claim rằng M1–M4/M6 đã nghiệm thu trên dữ liệu thực. Việc đọc schema không chứng minh round-trip annotation.
- Chưa xác nhận thao tác Load unpacked và popup từ toolbar của Chrome/Edge thật. Hành vi extension đã có test API giả lập; thử nạp trong Edge headless không cung cấp bằng chứng native UI nên không tính là pass.
- Bản này chạy local theo quy tắc demo offline; chưa deploy HTTPS hoặc phát hành Chrome Web Store. Gói website tĩnh đã sẵn để host ở root; workspace/API/scene vẫn chạy local.
- Một track liên tục/phiên, tối thiểu hai keyframe. Track có outside bị chặn. Không import ZIP, không nhiều account đồng thời hoặc nhiều process dùng chung state-dir.
- Prediction theo cuboid upright/yaw global của core hiện hữu; chưa hỗ trợ nội suy đủ roll/pitch. Shape thủ công được giữ nguyên khi PATCH.
- Sau chỉnh sửa, confidence được vô hiệu hóa và tính lại bằng lần sinh tiếp theo; chưa tối ưu chỉ một đoạn. Tiến độ theo frame hiện nằm ở bước T15, chưa có callback trong bước phương pháp C.
- Race sau preflight phụ thuộc xử lý annotation version của CVAT server; thử hai tab và kiểm tra version trên job đích trước khi dùng dữ liệu sản xuất.

Nhóm tích hợp tiếp tục theo checklist “Nghiệm thu trên CVAT thật” trong `web/README.md`: hai xe cùng nhãn, offset/step, sample 21, bảo toàn keyframe/track khác, sửa–Save–reload, xung đột, token hết hạn, bấm lặp và mở bằng cả website/extension.
